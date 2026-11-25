"""Deterministic BibTeX key generation, escaping, and citation-coverage verification."""

from __future__ import annotations

import re
import unicodedata

from aether.domain.errors import ValidationError
from aether.domain.schemas import PaperRecordSummary, StrictRecord
from aether.storage.repositories import ProjectRepository

_SAFE_KEY_RE = re.compile(r"[^a-z0-9_]")
_UNSAFE_BIB_RE = re.compile(r"[@{}]")


class BibtexEntryRecord(StrictRecord):
    citation_key: str
    paper_id: str | None = None
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None
    is_synthetic: bool = False


def clean_bib_field(raw: str | None) -> str:
    if not raw:
        return ""
    norm = unicodedata.normalize("NFKC", raw).strip()
    norm = norm.replace("\\", " ").replace("{", "(").replace("}", ")")
    return " ".join(norm.split())


def make_stable_citation_key(paper: PaperRecordSummary) -> str:
    surname = "anon"
    if paper.authors:
        first = unicodedata.normalize("NFKD", paper.authors[0]).encode("ascii", "ignore").decode("ascii").lower()
        parts = [p for p in re.split(r"[\s,]+", first) if p]
        if parts:
            surname = _SAFE_KEY_RE.sub("", parts[-1] if "," not in paper.authors[0] else parts[0]) or "anon"
    year_str = str(paper.year) if paper.year else "nd"
    short_id = _SAFE_KEY_RE.sub("", paper.paper_id.lower())[:6]
    return f"{surname}{year_str}_{short_id}"


def build_verified_bibtex(
    repo: ProjectRepository,
    *,
    cited_evidence_ids: set[str],
) -> tuple[dict[str, str], list[BibtexEntryRecord], str]:
    """Map evidence_ids -> verified citation keys and render BibTeX ONLY for cited verified sources."""
    ev_rows = {str(r["evidence_id"]): r for r in repo.list_evidence(limit=500)}
    src_rows = {str(r["source_id"]): r for r in repo.list_sources()}
    papers, _ = repo.list_papers(limit=500, offset=0)
    papers_by_id = {p.paper_id: p for p in papers}

    evidence_to_key: dict[str, str] = {}
    entries_by_key: dict[str, BibtexEntryRecord] = {}

    for ev_id in sorted(cited_evidence_ids):
        ev = ev_rows.get(ev_id)
        if ev is None or ev["status"] != "span_verified":
            raise ValidationError(
                f"Cannot cite unverified or unknown evidence_id '{ev_id}'.",
                code="unverified_citation_reference",
            )
        src = src_rows.get(str(ev["source_id"]))
        if src is None:
            raise ValidationError(f"Evidence '{ev_id}' lacks source record.", code="missing_citation_source")
        paper_id = str(src["paper_id"]) if src.get("paper_id") is not None else None
        if paper_id and paper_id in papers_by_id:
            paper = papers_by_id[paper_id]
            if paper.status == "retracted_excluded" and not paper.retraction_override_reason:
                raise ValidationError(
                    f"Cannot cite excluded retracted paper '{paper.display_title}'.",
                    code="retracted_citation_blocked",
                )
            key = make_stable_citation_key(paper)
            evidence_to_key[ev_id] = key
            entries_by_key.setdefault(
                key,
                BibtexEntryRecord(
                    citation_key=key,
                    paper_id=paper.paper_id,
                    title=clean_bib_field(paper.display_title),
                    authors=tuple(clean_bib_field(a) for a in paper.authors) or ("Unknown Author",),
                    year=paper.year,
                    venue=clean_bib_field(paper.venue) or "Unverified Venue",
                    doi=paper.normalized_doi,
                    url=src.get("origin") if str(src.get("origin", "")).startswith("https://") else None,
                ),
            )
        else:
            # Local user-supplied or synthetic source without external paper row
            origin = str(src.get("origin") or "local-source")
            key = f"local_{str(src['sha256'])[:10]}"
            evidence_to_key[ev_id] = key
            is_syn = "synthetic" in origin.lower() or "fixture" in origin.lower()
            entries_by_key.setdefault(
                key,
                BibtexEntryRecord(
                    citation_key=key,
                    paper_id=None,
                    title="Sample Synthetic Calibration Study" if is_syn else clean_bib_field(origin),
                    authors=("AETHER Synthetic Fixture",) if is_syn else ("Local Source Author",),
                    year=2025,
                    venue="Local Workspace Source",
                    doi=None,
                    url=None,
                    is_synthetic=is_syn,
                ),
            )

    bib_chunks: list[str] = []
    ordered = list(entries_by_key.values())
    for ent in ordered:
        author_str = " and ".join(ent.authors)
        fields = [
            f"  title = {{{clean_bib_field(ent.title)}}}",
            f"  author = {{{clean_bib_field(author_str)}}}",
        ]
        if ent.year is not None:
            fields.append(f"  year = {{{ent.year}}}")
        if ent.venue:
            fields.append(f"  journal = {{{clean_bib_field(ent.venue)}}}")
        if ent.doi:
            fields.append(f"  doi = {{{clean_bib_field(ent.doi)}}}")
        if ent.url:
            fields.append(f"  url = {{{clean_bib_field(ent.url)}}}")
        if ent.is_synthetic:
            fields.append("  note = {Synthetic test fixture source}")
        body = ",\n".join(fields)
        bib_chunks.append(f"@article{{{ent.citation_key},\n{body}\n}}")

    return evidence_to_key, ordered, "\n\n".join(bib_chunks) + ("\n" if bib_chunks else "")
