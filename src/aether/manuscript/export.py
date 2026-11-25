"""Manuscript draft & verified export gate, sanitized output staging, and zip-slip-safe bundling (STG-18)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Literal

from aether.domain.errors import StaleApprovalError, ValidationError
from aether.domain.ids import new_uuid, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord, StrictRecord
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import extract_document_references, load_section_ast_by_path
from aether.manuscript.bibtex import build_verified_bibtex
from aether.manuscript.latex import (
    compile_tex_sandboxed,
    render_manuscript_latex,
    temporary_tex_workdir,
)
from aether.manuscript.renderer import render_section_markdown
from aether.manuscript.review import evaluate_manuscript_findings
from aether.manuscript.schema import SectionDocument
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.writing_style.selection import assert_evidence_not_style_only


class ExportBundleResult(StrictRecord):
    bundle_artifact_id: str
    mode: Literal["draft", "verified"]
    manuscript_hash: str
    compiler_status: str
    compiler_detail: str
    pdf_generated: bool
    is_synthetic: bool
    file_count: int
    files: tuple[str, ...]
    bundle_sha256: str
    output_dir_relative: str


def _safe_arcname(rel_path: str) -> str:
    clean = rel_path.replace("\\", "/").lstrip("/")
    parts = [p for p in clean.split("/") if p]
    if not parts or any(p in {".", ".."} or ":" in p for p in parts):
        raise ValidationError(f"Unsafe archive path '{rel_path}' rejected", code="unsafe_archive_path")
    return "/".join(parts)


def export_manuscript_bundle(
    *,
    project_root: Path,
    repo: ProjectRepository,
    title: str,
    mode: Literal["draft", "verified"] = "verified",
    compile_pdf: bool = True,
    compiler_override: Path | None = None,
) -> ExportBundleResult:
    """Enforce verified export gates and emit sanitized LaTeX/Markdown/BibTeX/Figure/Reproducibility bundle."""
    sections_meta = repo.list_sections()
    if not sections_meta:
        raise ValidationError("Cannot export an empty manuscript with zero sections.", code="empty_manuscript")

    manuscript_hash = repo.compute_current_manuscript_hash()

    # Load all validated section ASTs in canonical order
    section_docs: list[SectionDocument] = []
    all_ev_ids: set[str] = set()
    all_fig_ids: set[str] = set()
    for sec in sections_meta:
        rel = sec.get("ast_relative_path")
        if not rel:
            continue
        doc = load_section_ast_by_path(project_root, str(rel))
        section_docs.append(doc)
        ev_ids, _res_ids, fig_ids = extract_document_references(doc)
        all_ev_ids.update(ev_ids)
        all_fig_ids.update(fig_ids)

    # Enforce hard export gates for verified mode
    existing_issues = repo.list_review_issues(include_stale=False)
    live_findings = evaluate_manuscript_findings(project_root=project_root, repo=repo)
    open_blocking = [
        i for i in existing_issues if i["status"] == "open" and i["severity"] in {"critical", "major"}
    ]
    live_blocking = [i for i in live_findings if i["severity"] in {"critical", "major"}]

    if mode == "verified":
        assert_evidence_not_style_only(repo, evidence_ids=sorted(all_ev_ids))
        with db_session(repo.db_path) as conn:
            orig_row = conn.execute(
                "SELECT status FROM originality_checks WHERE manuscript_hash = ? ORDER BY created_at DESC LIMIT 1",
                (manuscript_hash,),
            ).fetchone()
            latest_orig = (
                conn.execute(
                    "SELECT status FROM originality_checks ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
                if orig_row is None
                else None
            )
        if orig_row is not None and str(orig_row["status"]) in {"flagged_needs_review", "blocked"}:
            raise ValidationError(
                "Verified export blocked by unresolved originality overlap review finding.",
                code="originality_flagged_blocks_export",
            )
        if latest_orig is not None and str(latest_orig["status"]) in {"flagged_needs_review", "blocked"}:
            raise ValidationError(
                "Manuscript changed after a prior originality overlap finding; re-run originality check before verified export.",
                code="originality_recheck_required",
            )
        if open_blocking or live_blocking:
            raise ValidationError(
                f"Verified export blocked: {len(open_blocking)} open stored and {len(live_blocking)} live critical/major review findings remain.",
                code="verified_export_blocked_by_review",
            )
        approval = repo.get_latest_approval_for_kind(
            kind=ApprovalKind.FINAL_MANUSCRIPT,
            target_hash=manuscript_hash,
        )
        if approval is None or approval.status != "approved":
            latest_any = repo.get_latest_approval_for_kind(kind=ApprovalKind.FINAL_MANUSCRIPT)
            if latest_any is not None and latest_any.status == "stale":
                raise StaleApprovalError(
                    "Manuscript changed after previous approval; obtain a fresh final_manuscript approval for the current hash.",
                    current_target_hash=manuscript_hash,
                )
            raise ValidationError(
                f"Verified export requires an approved FINAL_MANUSCRIPT approval matching hash {manuscript_hash}.",
                code="final_manuscript_approval_required",
            )

    # Resolve verified BibTeX + authoritative SQLite experiment numbers
    evidence_to_key, bib_entries, bib_text = build_verified_bibtex(repo, cited_evidence_ids=all_ev_ids)
    result_values: dict[str, float | int] = {}
    for row in repo.list_experiment_results(limit=500):
        val = json.loads(str(row["value_json"]))
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            result_values[str(row["result_id"])] = val

    # Stage generated figures strictly from verified project figure artifacts
    figure_bytes: dict[str, bytes] = {}
    figure_filenames: dict[str, str] = {}
    for idx, fig_id in enumerate(sorted(all_fig_ids), start=1):
        art = repo.get_artifact(fig_id)
        if art is None or art["kind"] not in {"figure_png", "figure_svg"}:
            raise ValidationError(f"Missing referenced figure artifact '{fig_id}'.", code="missing_figure_artifact")
        ext = "png" if art["kind"] == "figure_png" else "svg"
        fname = f"figure_{idx}_{fig_id[:8]}.{ext}"
        abs_fig = safe_resolve_under(project_root, str(art["relative_path"]))
        figure_bytes[f"figures/{fname}"] = abs_fig.read_bytes()
        figure_filenames[fig_id] = fname

    is_synthetic = any(doc.is_synthetic for doc in section_docs) or any(e.is_synthetic for e in bib_entries)
    draft_mode = mode == "draft"

    # Build Markdown document
    md_parts: list[str] = []
    if draft_mode:
        md_parts.append(f"> **DRAFT WATERMARK**: Unverified draft export (`{manuscript_hash[:12]}`). Not approved for final submission.\n")
    if is_synthetic:
        md_parts.append("> **Notice**: Contains sample synthetic workspace fixture data (not original empirical work).\n")
    md_parts.append(f"# {title}\n")
    for doc in section_docs:
        md_parts.append(
            render_section_markdown(
                doc,
                evidence_citations=evidence_to_key,
                result_values=result_values,
            )
        )
    manuscript_md = "\n".join(md_parts).strip() + "\n"

    # Build safe escaped LaTeX
    latex_source = render_manuscript_latex(
        title=title,
        sections=section_docs,
        evidence_citations=evidence_to_key,
        result_values=result_values,
        figure_filenames=figure_filenames,
        bib_filename="references",
        draft_watermark=draft_mode,
    )

    # Compile in isolated temp dir using -no-shell-escape (if compiler available & requested)
    compiler_status = "skipped"
    compiler_detail = "PDF compilation skipped by request."
    compiled_pdf_bytes: bytes | None = None
    if compile_pdf:
        with temporary_tex_workdir() as tmp_dir:
            tmp_root = Path(tmp_dir)
            (tmp_root / "figures").mkdir(parents=True, exist_ok=True)
            for rel_fig, data in figure_bytes.items():
                (tmp_root / rel_fig).write_bytes(data)
            (tmp_root / "references.bib").write_text(bib_text or "% Empty bibliography\n", encoding="utf-8")
            (tmp_root / "paper.tex").write_text(latex_source, encoding="utf-8")
            compiler_status, pdf_path, compiler_detail = compile_tex_sandboxed(
                workdir=tmp_root,
                compiler=compiler_override,
            )
            if compiler_status == "compiled_pdf" and pdf_path is not None:
                compiled_pdf_bytes = pdf_path.read_bytes()

    review_report = {
        "manuscript_hash": manuscript_hash,
        "export_mode": mode,
        "is_synthetic": is_synthetic,
        "stored_issues": existing_issues,
        "live_findings": live_findings,
        "open_blocking_count": len(open_blocking) + len(live_blocking),
        "evaluated_at": utc_now_iso(),
    }
    reproducibility_manifest = {
        "manuscript_hash": manuscript_hash,
        "export_mode": mode,
        "compiler_status": compiler_status,
        "compiler_detail": compiler_detail,
        "pdf_generated": compiled_pdf_bytes is not None,
        "section_revisions": [
            {
                "section_id": s["section_id"],
                "kind": s["kind"],
                "revision_id": s["current_revision_id"],
                "content_hash": s["content_hash"],
            }
            for s in sections_meta
        ],
        "cited_bibtex_keys": [e.citation_key for e in bib_entries],
        "external_pdf_redistribution": "excluded_by_policy",
        "exported_at": utc_now_iso(),
    }

    staged_files: dict[str, bytes] = {
        "manuscript.md": manuscript_md.encode("utf-8"),
        "paper.tex": latex_source.encode("utf-8"),
        "references.bib": (bib_text or "% No external citations referenced.\n").encode("utf-8"),
        "reports/review_report.json": json.dumps(review_report, indent=2, sort_keys=True).encode("utf-8"),
        "reproducibility/manifest.json": json.dumps(reproducibility_manifest, indent=2, sort_keys=True).encode("utf-8"),
        **figure_bytes,
    }
    if compiled_pdf_bytes is not None:
        staged_files["paper.pdf"] = compiled_pdf_bytes

    # Write sanitized deliverables to project_root/output/ safely
    out_dir = safe_resolve_under(project_root, "output")
    out_dir.mkdir(parents=True, exist_ok=True)
    for rel_file, data in staged_files.items():
        safe_rel = _safe_arcname(rel_file)
        dest = safe_resolve_under(out_dir, safe_rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    # Create deterministic zip archive
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_file in sorted(staged_files):
            safe_rel = _safe_arcname(rel_file)
            zinfo = zipfile.ZipInfo(filename=safe_rel, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zinfo, staged_files[rel_file])

    zip_bytes = zip_buf.getvalue()
    blobs_root = project_root / "sources" / "blobs"
    zip_sha, _ = put_blob_bytes(blobs_root, zip_bytes)
    zip_rel = f"sources/blobs/{zip_sha[:2]}/{zip_sha}"
    bundle_artifact_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=bundle_artifact_id,
            kind=f"{mode}_export_bundle",
            relative_path=zip_rel,
            sha256=zip_sha,
            bytes=len(zip_bytes),
            schema_version=1,
            producer_stage="STG-18",
            created_at=utc_now(),
        )
    )

    return ExportBundleResult(
        bundle_artifact_id=bundle_artifact_id,
        mode=mode,
        manuscript_hash=manuscript_hash,
        compiler_status=compiler_status,
        compiler_detail=compiler_detail,
        pdf_generated=compiled_pdf_bytes is not None,
        is_synthetic=is_synthetic,
        file_count=len(staged_files),
        files=tuple(sorted(_safe_arcname(f) for f in staged_files)),
        bundle_sha256=zip_sha,
        output_dir_relative="output",
    )
