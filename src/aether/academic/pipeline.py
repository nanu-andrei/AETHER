"""Deterministic orchestration pipelines for STG-05 discovery, STG-06 screening, and STG-07 acquisition."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from aether.academic.clients import (
    ArxivClient,
    CrossrefClient,
    OpenAlexClient,
    SemanticScholarClient,
    UnpaywallClient,
    sanitize_provider_error,
)
from aether.academic.download import (
    DownloadBroker,
    DownloadOutcome,
    validate_pdf_bytes,
    validate_public_url,
)
from aether.academic.identity import (
    deduplicate_candidates,
    extract_arxiv_id,
    match_selected_paper,
    normalize_doi,
    normalize_title,
)
from aether.academic.models import (
    AcademicProvider,
    AcquisitionManifest,
    CandidateLocation,
    DiscoveryReport,
    PaperCandidate,
    ScreeningDecisionItem,
    ScreeningReport,
    SelectedResolution,
)
from aether.config.project_config import ProjectConfig, SelectedPaperInput
from aether.config.settings import Settings
from aether.domain.errors import ValidationError
from aether.domain.ids import new_uuid, sha256_json, utc_now
from aether.domain.schemas import ArtifactRecord, PaperRecordSummary, SourceSummary
from aether.domain.statuses import ApprovalKind
from aether.storage.blobs import put_blob_bytes
from aether.storage.repositories import ProjectRepository

logger = logging.getLogger(__name__)


def _loc_to_dict(loc: CandidateLocation) -> dict[str, Any]:
    return loc.model_dump(mode="json")


class AcademicPipeline:
    """Coordinated multi-provider discovery, conservative screening, and lawful OA acquisition."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        download_client: httpx.Client | None = None,
        dns_resolver: Any | None = None,
    ) -> None:
        self.settings = settings
        # Keep short limiter intervals in tests when an injected client is passed
        interval_scale = 0.0 if http_client is not None else 1.0
        self.openalex = OpenAlexClient(settings, client=http_client, min_interval_seconds=0.15 * interval_scale)
        self.semantic_scholar = SemanticScholarClient(
            settings,
            client=http_client,
            min_interval_seconds=1.05 * interval_scale,
        )
        self.crossref = CrossrefClient(settings, client=http_client, min_interval_seconds=0.2 * interval_scale)
        self.arxiv = ArxivClient(settings, client=http_client, min_interval_seconds=3.0 * interval_scale)
        self.unpaywall = UnpaywallClient(settings, client=http_client, min_interval_seconds=0.2 * interval_scale)
        self.downloader = DownloadBroker(
            max_bytes=settings.max_pdf_bytes,
            client=download_client or http_client,
            resolver=dns_resolver,
        )

    def _query_providers(
        self,
        repo: ProjectRepository,
        query: str,
        *,
        providers: tuple[str, ...],
        limit_per_provider: int,
    ) -> tuple[list[PaperCandidate], list[str]]:
        collected: list[PaperCandidate] = []
        warnings: list[str] = []
        clients: dict[str, AcademicProvider] = {
            "openalex": self.openalex,
            "semantic_scholar": self.semantic_scholar,
            "crossref": self.crossref,
            "arxiv": self.arxiv,
        }
        for name in providers:
            adapter = clients.get(name)
            if adapter is None:
                continue
            try:
                page = adapter.search(query, limit=limit_per_provider)
                repo.record_discovery_query(
                    query_text=query,
                    provider_id=name,
                    cursor_or_offset=page.next_cursor,
                    result_count=len(page.items),
                    status="completed",
                )
                collected.extend(page.items)
            except Exception as exc:
                safe_msg = sanitize_provider_error(str(exc))
                logger.warning("Discovery provider %s failed for query '%s': %s", name, query[:80], safe_msg)
                repo.record_discovery_query(
                    query_text=query,
                    provider_id=name,
                    cursor_or_offset=None,
                    result_count=0,
                    status="failed",
                    error_detail=safe_msg[:300],
                )
                warnings.append(f"{name}: {safe_msg}")
        return collected, warnings

    def _resolve_selected_input(
        self,
        repo: ProjectRepository,
        sel: SelectedPaperInput,
        *,
        providers: tuple[str, ...],
        warnings: list[str],
    ) -> SelectedResolution:
        direct_candidates: list[PaperCandidate] = []
        doi = normalize_doi(sel.doi)
        if doi is not None:
            for name, adapter in (
                ("crossref", self.crossref),
                ("openalex", self.openalex),
                ("semantic_scholar", self.semantic_scholar),
            ):
                if name not in providers:
                    continue
                try:
                    found = adapter.resolve_doi(doi)
                    if found is not None:
                        direct_candidates.append(found)
                except Exception as exc:
                    warnings.append(f"{name} DOI lookup ({doi}): {sanitize_provider_error(str(exc))}")

        if sel.url:
            arxiv_id = extract_arxiv_id(sel.url)
            if arxiv_id and "arxiv" in providers:
                try:
                    found_arxiv = self.arxiv.resolve_id(arxiv_id)
                    if found_arxiv is not None:
                        direct_candidates.append(found_arxiv)
                except Exception as exc:
                    warnings.append(f"arxiv lookup ({arxiv_id}): {sanitize_provider_error(str(exc))}")
            url_doi = normalize_doi(sel.url)
            if url_doi and url_doi != doi:
                for name, adapter in (
                    ("crossref", self.crossref),
                    ("openalex", self.openalex),
                    ("semantic_scholar", self.semantic_scholar),
                ):
                    if name not in providers:
                        continue
                    try:
                        found = adapter.resolve_doi(url_doi)
                        if found is not None:
                            direct_candidates.append(found)
                    except Exception as exc:
                        warnings.append(f"{name} URL-DOI lookup: {sanitize_provider_error(str(exc))}")

        if sel.title:
            found_by_title, title_warnings = self._query_providers(
                repo,
                sel.title,
                providers=providers,
                limit_per_provider=5,
            )
            direct_candidates.extend(found_by_title)
            warnings.extend(title_warnings)

        return match_selected_paper(sel, direct_candidates)

    def _enrich_unpaywall(self, cand: PaperCandidate, warnings: list[str]) -> PaperCandidate:
        if not cand.normalized_doi or not self.settings.unpaywall_email:
            return cand
        try:
            oa_locs = self.unpaywall.lookup_doi(cand.normalized_doi)
        except Exception as exc:
            warnings.append(f"unpaywall ({cand.normalized_doi}): {sanitize_provider_error(str(exc))}")
            return cand
        if not oa_locs:
            return cand
        existing = {(loc.provider_id, loc.resolved_url): loc for loc in cand.locations}
        for loc in oa_locs:
            existing[(loc.provider_id, loc.resolved_url)] = loc
        return cand.model_copy(update={"locations": tuple(existing.values())})

    def discover_and_screen(
        self,
        *,
        project_id: str,
        repo: ProjectRepository,
        cfg: ProjectConfig,
        queries: list[str] | None = None,
        selected_papers: list[SelectedPaperInput] | None = None,
        providers: tuple[str, ...] = ("openalex", "semantic_scholar", "crossref", "arxiv"),
        limit_per_provider: int = 8,
    ) -> tuple[DiscoveryReport, ScreeningReport, list[PaperRecordSummary]]:
        warnings: list[str] = []
        raw_candidates: list[PaperCandidate] = []
        query_list = [q.strip() for q in (queries or ()) if q.strip()]
        selected_list = list(selected_papers) if selected_papers is not None else list(cfg.research.selected_papers)

        for q in query_list:
            found, q_warnings = self._query_providers(
                repo,
                q,
                providers=providers,
                limit_per_provider=min(limit_per_provider, cfg.discovery.max_candidates),
            )
            raw_candidates.extend(found)
            warnings.extend(q_warnings)

        # Resolve user-selected papers accurately without silent mismatching.
        resolutions: list[SelectedResolution] = []
        persisted_records: list[PaperRecordSummary] = []

        for sel in selected_list:
            res = self._resolve_selected_input(repo, sel, providers=providers, warnings=warnings)
            if res.outcome == "exact" and res.candidates:
                winner = self._enrich_unpaywall(res.candidates[0], warnings)
                # Ensure Crossref retraction metadata is merged when DOI exists
                if winner.normalized_doi and "crossref" in providers and winner.provider_id != "crossref":
                    try:
                        cr_hit = self.crossref.resolve_doi(winner.normalized_doi)
                        if cr_hit is not None:
                            winner = deduplicate_candidates([winner, cr_hit])[0]
                    except Exception as exc:
                        warnings.append(f"crossref verify ({winner.normalized_doi}): {sanitize_provider_error(str(exc))}")

                rec = repo.upsert_paper_candidate(
                    normalized_doi=winner.normalized_doi,
                    normalized_title=winner.normalized_title,
                    display_title=winner.display_title,
                    year=winner.year,
                    authors=list(winner.authors),
                    venue=winner.venue,
                    publication_type=winner.publication_type,
                    abstract=winner.abstract,
                    status="retracted_excluded" if winner.retraction_status == "retracted" else "included",
                    user_selected=True,
                    retraction_status=winner.retraction_status,
                    provider_id=winner.provider_id,
                    version_type=winner.version_type,
                    source_url=winner.source_url,
                    locations=[_loc_to_dict(loc) for loc in winner.locations],
                    extra_metadata=winner.metadata,
                    screening_reason=res.reason,
                    selected_input=res.input_ref,
                )
                persisted_records.append(rec)
                resolutions.append(res.model_copy(update={"matched_paper_id": rec.paper_id}))
            elif res.outcome == "ambiguous" and res.candidates:
                placeholder_title = normalize_title(sel.title or sel.doi or sel.url or "unresolved-selected-paper")
                display = sel.title or sel.doi or sel.url or "Ambiguous selected paper"
                cand_dicts = [
                    {
                        "display_title": c.display_title,
                        "normalized_title": c.normalized_title,
                        "normalized_doi": c.normalized_doi,
                        "year": c.year,
                        "authors": list(c.authors),
                        "venue": c.venue,
                        "abstract": c.abstract,
                        "retraction_status": c.retraction_status,
                        "provider_id": c.provider_id,
                        "locations": [_loc_to_dict(loc) for loc in c.locations],
                    }
                    for c in res.candidates
                ]
                rec = repo.upsert_paper_candidate(
                    normalized_doi=None,
                    normalized_title=f"selected:{placeholder_title}:{sha256_json(res.input_ref)[:8]}",
                    display_title=display,
                    year=None,
                    authors=[],
                    venue=None,
                    publication_type=None,
                    abstract=None,
                    status="ambiguous",
                    user_selected=True,
                    retraction_status="unknown",
                    provider_id="user_selected",
                    version_type="unresolved_selection",
                    source_url=sel.url,
                    locations=[],
                    extra_metadata={"ambiguity_candidates": cand_dicts},
                    screening_reason=res.reason,
                    selected_input=res.input_ref,
                )
                persisted_records.append(rec)
                resolutions.append(res.model_copy(update={"matched_paper_id": rec.paper_id}))
            else:
                placeholder_title = normalize_title(sel.title or sel.doi or sel.url or "unresolved-selected-paper")
                display = sel.title or sel.doi or sel.url or "Unresolved selected paper"
                rec = repo.upsert_paper_candidate(
                    normalized_doi=normalize_doi(sel.doi),
                    normalized_title=f"unresolved:{placeholder_title}:{sha256_json(res.input_ref)[:8]}",
                    display_title=display,
                    year=None,
                    authors=[],
                    venue=None,
                    publication_type=None,
                    abstract=None,
                    status="unresolved_selected",
                    user_selected=True,
                    retraction_status="unknown",
                    provider_id="user_selected",
                    version_type="unresolved_selection",
                    source_url=sel.url,
                    locations=[],
                    extra_metadata={},
                    screening_reason=res.reason,
                    selected_input=res.input_ref,
                )
                persisted_records.append(rec)
                resolutions.append(res.model_copy(update={"matched_paper_id": rec.paper_id}))

        deduped = deduplicate_candidates(raw_candidates)[: cfg.discovery.max_candidates]
        selected_dois = {r.normalized_doi for r in persisted_records if r.normalized_doi}
        selected_titles = {r.normalized_title for r in persisted_records}

        for idx, cand in enumerate(deduped):
            if cand.normalized_doi and cand.normalized_doi in selected_dois:
                continue
            if cand.normalized_title in selected_titles:
                continue
            enriched = self._enrich_unpaywall(cand, warnings) if idx < cfg.discovery.max_auto_selected else cand
            auto_include = idx < cfg.discovery.max_auto_selected
            if enriched.retraction_status == "retracted":
                status_val = "retracted_excluded"
                reason = "Automatically excluded because provider metadata flags this work as retracted."
            elif cfg.discovery.open_access_only and not any(
                loc.url_type == "pdf" and loc.access_status == "open_access" for loc in enriched.locations
            ):
                status_val = "discovered" if auto_include else "excluded"
                reason = "Retained as metadata candidate pending open-access PDF verification."
            else:
                status_val = "included" if auto_include else "discovered"
                reason = (
                    "Auto-included candidate ranked within discovery quota."
                    if auto_include
                    else "Discovered candidate awaiting screening selection."
                )
            rec = repo.upsert_paper_candidate(
                normalized_doi=enriched.normalized_doi,
                normalized_title=enriched.normalized_title,
                display_title=enriched.display_title,
                year=enriched.year,
                authors=list(enriched.authors),
                venue=enriched.venue,
                publication_type=enriched.publication_type,
                abstract=enriched.abstract,
                status=status_val,
                user_selected=False,
                retraction_status=enriched.retraction_status,
                provider_id=enriched.provider_id,
                version_type=enriched.version_type,
                source_url=enriched.source_url,
                locations=[_loc_to_dict(loc) for loc in enriched.locations],
                extra_metadata=enriched.metadata,
                screening_reason=reason,
            )
            persisted_records.append(rec)

        screening_items: list[ScreeningDecisionItem] = []
        included_c = excluded_c = ret_excl_c = ret_pin_c = ambig_c = 0
        for rec in persisted_records:
            st = rec.status
            if st == "included" or st == "acquired":
                included_c += 1
                dec: Any = "included"
            elif st == "excluded":
                excluded_c += 1
                dec = "excluded"
            elif st == "retracted_excluded":
                ret_excl_c += 1
                dec = "retracted_excluded"
            elif st == "retracted_pinned":
                ret_pin_c += 1
                dec = "retracted_pinned"
            elif st == "ambiguous":
                ambig_c += 1
                dec = "ambiguous"
            elif st == "unresolved_selected":
                ambig_c += 1
                dec = "unresolved_selected"
            else:
                excluded_c += 1
                dec = "excluded"
            screening_items.append(
                ScreeningDecisionItem(
                    paper_id=rec.paper_id,
                    decision=dec,
                    retraction_status=rec.retraction_status,  # type: ignore[arg-type]
                    user_selected=rec.user_selected,
                    reason=rec.screening_reason or "Screened via deterministic discovery rules.",
                )
            )

        disc_report = DiscoveryReport(
            project_id=project_id,
            queries_executed=len(query_list),
            total_candidates=len(raw_candidates),
            deduped_papers=len(deduped),
            selected_resolutions=tuple(resolutions),
            warnings=tuple(dict.fromkeys(warnings)),
        )
        screen_report = ScreeningReport(
            project_id=project_id,
            included_count=included_c,
            excluded_count=excluded_c,
            retracted_excluded_count=ret_excl_c,
            retracted_pinned_count=ret_pin_c,
            ambiguous_count=ambig_c,
            items=tuple(screening_items),
        )
        return disc_report, screen_report, persisted_records

    def acquire_paper_pdf(
        self,
        *,
        project_id: str,
        project_root: Path,
        repo: ProjectRepository,
        paper_id: str,
        explicit_url: str | None = None,
        run_id: str | None = None,
        producer_stage: str = "STG-07",
    ) -> tuple[str, SourceSummary | None, str | None, str]:
        """Attempt lawful OA PDF acquisition for a paper; surface waiver/manual fallback if unavailable."""
        paper = repo.get_paper(paper_id)
        override_ok = len((paper.retraction_override_reason or "").strip()) >= 8
        if (paper.retraction_status == "retracted" or paper.status == "retracted_excluded") and not override_ok:
            raise ValidationError(
                "Retracted paper cannot be acquired without an explicit scientific override reason (>= 8 chars).",
                code="retracted_paper_excluded",
            )

        candidate_urls: list[tuple[str, str | None, str]] = []
        if explicit_url:
            validate_public_url(explicit_url, resolver=self.downloader._resolver)
            candidate_urls.append((explicit_url.strip(), None, "explicit_oa_url"))
        else:
            # Prefer direct PDF OA locations first, then public HTML landing pages to inspect citation_pdf_url
            for loc in paper.locations:
                if loc.url_type == "pdf":
                    candidate_urls.append((loc.resolved_url, loc.declared_license, loc.provider_id))
            for loc in paper.locations:
                if loc.url_type == "html":
                    candidate_urls.append((loc.resolved_url, loc.declared_license, loc.provider_id))

        paywalled_reasons: list[str] = []
        for cand_url, lic, prov in candidate_urls:
            try:
                validate_public_url(cand_url, resolver=self.downloader._resolver)
            except Exception as exc:
                paywalled_reasons.append(f"{prov}: {exc}")
                continue

            outcome: DownloadOutcome
            if cand_url.lower().endswith(".pdf") or any(
                loc.resolved_url == cand_url and loc.url_type == "pdf" for loc in paper.locations
            ):
                outcome = self.downloader.download_pdf(cand_url)
                if outcome.kind == "rejected" and outcome.extracted_pdf_links:
                    # Try safe extracted PDF link from landing HTML once
                    for pdf_link in outcome.extracted_pdf_links[:2]:
                        try:
                            outcome = self.downloader.download_pdf(pdf_link)
                            if outcome.kind == "pdf":
                                cand_url = outcome.final_url
                                break
                        except Exception as exc:
                            paywalled_reasons.append(str(exc))
                            continue
            else:
                html_res = self.downloader.download_public_html(cand_url)
                if html_res.kind == "paywalled_no_access":
                    paywalled_reasons.append(html_res.reason)
                    continue
                if html_res.extracted_pdf_links:
                    downloaded = None
                    for pdf_link in html_res.extracted_pdf_links[:2]:
                        try:
                            pdf_res = self.downloader.download_pdf(pdf_link)
                            if pdf_res.kind == "pdf":
                                downloaded = pdf_res
                                cand_url = pdf_res.final_url
                                break
                            if pdf_res.kind == "paywalled_no_access":
                                paywalled_reasons.append(pdf_res.reason)
                        except Exception as exc:
                            paywalled_reasons.append(str(exc))
                            continue
                    if downloaded is None:
                        continue
                    outcome = downloaded
                else:
                    continue

            if outcome.kind == "paywalled_no_access":
                paywalled_reasons.append(outcome.reason)
                continue
            if outcome.kind != "pdf":
                paywalled_reasons.append(outcome.reason)
                continue

            blob_root = project_root / "sources" / "blobs"
            sha, _blob_path = put_blob_bytes(blob_root, outcome.data)
            rel_path = f"sources/blobs/{sha[:2]}/{sha}"
            art = ArtifactRecord(
                artifact_id=new_uuid(),
                kind="acquired_pdf",
                relative_path=rel_path,
                sha256=sha,
                bytes=len(outcome.data),
                schema_version=1,
                producer_stage=producer_stage,
                created_at=utc_now(),
            )
            ver_id = paper.versions[0].version_id if paper.versions else None
            src_row = repo.register_source_file(
                artifact=art,
                source_type="pdf",
                access_status="open_access",
                origin=outcome.final_url,
                license_name=lic,
                paper_id=paper_id,
                version_id=ver_id,
            )
            host = (urlsplit(outcome.final_url).hostname or "unknown").lower()
            repo.add_paper_location(
                paper_id=paper_id,
                provider_id=prov,
                resolved_url=outcome.final_url,
                url_type="pdf",
                declared_license=lic,
                version_label="acquired",
                access_status="open_access",
                host=host,
            )
            repo.mark_paper_acquired(paper_id)
            source_summary = repo.get_source(str(src_row["source_id"]))
            return "acquired", source_summary, None, f"Acquired verified {outcome.page_count}-page PDF."

        detail = (
            "; ".join(dict.fromkeys(paywalled_reasons))
            if paywalled_reasons
            else "No lawful open-access PDF location is available for this paper."
        )
        approval_id: str | None = None
        if paper.user_selected and run_id:
            target_hash = sha256_json(
                {
                    "paper_id": paper.paper_id,
                    "doi": paper.normalized_doi,
                    "title": paper.display_title,
                    "reason": detail,
                }
            )
            approval = repo.create_or_get_pending_approval(
                run_id=run_id,
                kind=ApprovalKind.MISSING_SELECTED_PAPER_WAIVER,
                target_hash=target_hash,
            )
            approval_id = approval.approval_id
        return "paywalled_or_unavailable", None, approval_id, detail

    def attach_local_pdf(
        self,
        *,
        project_root: Path,
        repo: ProjectRepository,
        paper_id: str,
        raw_bytes: bytes,
        filename: str,
        license_name: str | None = "user_supplied_local",
    ) -> SourceSummary:
        paper = repo.get_paper(paper_id)
        override_ok = len((paper.retraction_override_reason or "").strip()) >= 8
        if (paper.retraction_status == "retracted" or paper.status == "retracted_excluded") and not override_ok:
            raise ValidationError(
                "Retracted paper cannot receive local PDF attachment without an explicit scientific override reason (>= 8 chars).",
                code="retracted_paper_excluded",
            )
        if len(raw_bytes) > self.settings.max_pdf_bytes:
            raise ValidationError(
                f"Uploaded PDF exceeds max limit ({self.settings.max_pdf_bytes} bytes)",
                code="upload_too_large",
            )
        page_count, _ = validate_pdf_bytes(raw_bytes)
        blob_root = project_root / "sources" / "blobs"
        sha, _ = put_blob_bytes(blob_root, raw_bytes)
        rel_path = f"sources/blobs/{sha[:2]}/{sha}"
        art = ArtifactRecord(
            artifact_id=new_uuid(),
            kind="local_supplied_pdf",
            relative_path=rel_path,
            sha256=sha,
            bytes=len(raw_bytes),
            schema_version=1,
            producer_stage="STG-07",
            created_at=utc_now(),
        )
        ver_id = paper.versions[0].version_id if paper.versions else None
        src_row = repo.register_source_file(
            artifact=art,
            source_type="pdf",
            access_status="local_user_supplied",
            origin=f"local-upload://{Path(filename).name}",
            license_name=license_name,
            paper_id=paper_id,
            version_id=ver_id,
        )
        repo.add_paper_location(
            paper_id=paper_id,
            provider_id="local_upload",
            resolved_url=f"local://{sha[:16]}/{Path(filename).name}",
            url_type="local",
            declared_license=license_name,
            version_label=f"local ({page_count}p)",
            access_status="local_user_supplied",
            host="localhost",
        )
        repo.mark_paper_acquired(paper_id)
        return repo.get_source(str(src_row["source_id"]))

    @staticmethod
    def build_acquisition_manifest(
        *,
        project_id: str,
        repo: ProjectRepository,
    ) -> AcquisitionManifest:
        papers, _ = repo.list_papers(limit=500, offset=0)
        acquired_ids: list[str] = []
        missing_selected: list[str] = []
        for p in papers:
            for s in p.sources:
                acquired_ids.append(s.source_id)
            if p.user_selected and not p.sources and p.status != "retracted_excluded":
                missing_selected.append(p.paper_id)
        return AcquisitionManifest(
            project_id=project_id,
            acquired_source_ids=tuple(dict.fromkeys(acquired_ids)),
            missing_selected_paper_ids=tuple(missing_selected),
            requires_waiver=bool(missing_selected),
        )
