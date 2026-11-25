"""Structured manuscript AST authoring, citation/result binding, diffing, and optimistic locking (STG-15)."""

from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any

from aether.domain.errors import NotFoundError, ValidationError
from aether.domain.ids import new_uuid, sha256_json, utc_now
from aether.domain.schemas import ArtifactRecord
from aether.manuscript.bibtex import build_verified_bibtex
from aether.manuscript.latex import latex_text
from aether.manuscript.renderer import render_section_markdown
from aether.manuscript.schema import (
    CitationRun,
    FigureRefBlock,
    Heading,
    LimitationBlock,
    Paragraph,
    ResultRun,
    SectionDocument,
    TableRefBlock,
    TextRun,
)
from aether.storage.blobs import put_blob_bytes
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.writing_style.selection import assert_evidence_not_style_only

SECTION_DISPLAY_ORDER: dict[str, int] = {
    "abstract": 10,
    "introduction": 20,
    "related_work": 30,
    "methodology": 40,
    "results": 50,
    "discussion": 60,
    "conclusion": 70,
    "limitations": 80,
}


def canonical_display_order(section_kind: str, fallback: int = 90) -> int:
    return SECTION_DISPLAY_ORDER.get(section_kind, fallback)


def extract_document_references(doc: SectionDocument) -> tuple[list[str], list[str], list[str]]:
    """Collect deduplicated ordered (evidence_ids, result_ids, figure_artifact_ids) from a SectionDocument."""
    ev_seen: dict[str, None] = {}
    res_seen: dict[str, None] = {}
    fig_seen: dict[str, None] = {}
    for block in doc.blocks:
        if isinstance(block, Paragraph):
            for run in block.runs:
                if isinstance(run, CitationRun):
                    for eid in run.evidence_ids:
                        ev_seen[eid] = None
                elif isinstance(run, ResultRun):
                    res_seen[run.result_id] = None
        elif isinstance(block, FigureRefBlock):
            fig_seen[block.artifact_id] = None
    return list(ev_seen.keys()), list(res_seen.keys()), list(fig_seen.keys())


def _collect_numeric_results(repo: ProjectRepository) -> dict[str, float | int]:
    out: dict[str, float | int] = {}
    for row in repo.list_experiment_results(limit=500):
        val = json.loads(str(row["value_json"]))
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            out[str(row["result_id"])] = val
    return out


def validate_section_grounding(
    repo: ProjectRepository,
    doc: SectionDocument,
) -> tuple[dict[str, str], dict[str, float | int]]:
    """Verify every CitationRun, ResultRun, FigureRefBlock, and prose block for grounded integrity."""
    ev_ids, res_ids, fig_ids = extract_document_references(doc)
    # Validate LaTeX safety early so unsafe commands never enter canonical AST state
    latex_text(doc.title)
    for block in doc.blocks:
        if isinstance(block, Heading):
            latex_text(block.text)
        elif isinstance(block, Paragraph):
            for run in block.runs:
                if isinstance(run, TextRun):
                    latex_text(run.text)
        elif isinstance(block, FigureRefBlock):
            latex_text(block.label)
            latex_text(block.caption)
        elif isinstance(block, TableRefBlock):
            latex_text(block.label)
            latex_text(block.caption)
            for h in block.headers:
                latex_text(h)
            for row in block.rows:
                if len(row) != len(block.headers):
                    raise ValidationError(
                        f"Table '{block.label}' row width {len(row)} does not match headers ({len(block.headers)}).",
                        code="invalid_table_dimensions",
                    )
                for cell in row:
                    latex_text(cell)
        elif isinstance(block, LimitationBlock):
            latex_text(block.text)

    assert_evidence_not_style_only(repo, evidence_ids=ev_ids)
    evidence_to_key, _entries, _bib = build_verified_bibtex(repo, cited_evidence_ids=set(ev_ids))
    result_values = _collect_numeric_results(repo)
    for rid in res_ids:
        if rid not in result_values:
            raise ValidationError(
                f"ResultRun references missing or non-numeric result_id '{rid}'.",
                code="unverified_result_reference",
            )
    for aid in fig_ids:
        art = repo.get_artifact(aid)
        if art is None or art["kind"] not in {"figure_png", "figure_svg"}:
            raise ValidationError(
                f"FigureRefBlock references unknown or invalid figure artifact_id '{aid}'.",
                code="unknown_figure_artifact",
            )
    return evidence_to_key, result_values


def load_section_ast_by_path(
    project_root: Path,
    relative_path: str,
) -> SectionDocument:
    abs_path = safe_resolve_under(project_root, relative_path)
    raw = json.loads(abs_path.read_text(encoding="utf-8"))
    payload = raw["ast"] if isinstance(raw, dict) and isinstance(raw.get("ast"), dict) else raw
    return SectionDocument.model_validate(payload)


def compute_markdown_diff(
    *,
    repo: ProjectRepository,
    project_root: Path,
    current_doc: SectionDocument,
    parent_revision_id: str | None,
    evidence_citations: dict[str, str],
    result_values: dict[str, float | int],
) -> tuple[str, int, int]:
    """Compute unified diff + (added, removed) counts against parent revision Markdown."""
    new_md = render_section_markdown(
        current_doc,
        evidence_citations=evidence_citations,
        result_values=result_values,
    )
    if not parent_revision_id:
        lines = new_md.splitlines()
        return "\n".join(f"+{ln}" for ln in lines), len(lines), 0

    parent_rec = repo.get_revision_record(parent_revision_id)
    if parent_rec is None:
        return "", 0, 0
    old_doc = load_section_ast_by_path(project_root, str(parent_rec["ast_relative_path"]))
    old_ev_ids, _, _ = extract_document_references(old_doc)
    # Build citation key map covering both old & current citations
    all_ev_ids = set(old_ev_ids) | set(evidence_citations.keys())
    merged_cites = dict(evidence_citations)
    missing = [eid for eid in all_ev_ids if eid not in merged_cites]
    if missing:
        try:
            old_map, _, _ = build_verified_bibtex(repo, cited_evidence_ids=set(missing))
            merged_cites.update(old_map)
        except ValidationError:
            for eid in missing:
                merged_cites[eid] = f"ev_{eid[:8]}"
    old_md = render_section_markdown(
        old_doc,
        evidence_citations=merged_cites,
        result_values=result_values,
    )
    diff_lines = list(
        difflib.unified_diff(
            old_md.splitlines(),
            new_md.splitlines(),
            fromfile=f"rev:{parent_revision_id[:8]}",
            tofile="current",
            lineterm="",
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return "\n".join(diff_lines), added, removed


def save_section_document(
    *,
    project_root: Path,
    repo: ProjectRepository,
    doc: SectionDocument,
    author_kind: str = "human",
    expected_revision_id: str | None = None,
    check_concurrency: bool = True,
) -> dict[str, Any]:
    """Validate grounding + concurrency, persist immutable AST blob + section revision, and return summary."""
    evidence_citations, result_values = validate_section_grounding(repo, doc)
    rendered_md = render_section_markdown(
        doc,
        evidence_citations=evidence_citations,
        result_values=result_values,
    )
    payload_dict = doc.model_dump(mode="json")
    payload_bytes = json.dumps(payload_dict, indent=2, sort_keys=True).encode("utf-8")
    blobs_root = project_root / "sources" / "blobs"
    ast_sha, _ = put_blob_bytes(blobs_root, payload_bytes)
    rel_path = f"sources/blobs/{ast_sha[:2]}/{ast_sha}"
    ast_artifact_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=ast_artifact_id,
            kind="section_ast",
            relative_path=rel_path,
            sha256=ast_sha,
            bytes=len(payload_bytes),
            schema_version=1,
            producer_stage="STG-15",
            created_at=utc_now(),
        )
    )

    claims_payload: list[dict[str, Any]] = []
    for block in doc.blocks:
        if isinstance(block, Paragraph):
            para_ev: list[tuple[str, str]] = []
            para_res: list[str] = []
            for run in block.runs:
                if isinstance(run, CitationRun):
                    para_ev.extend((eid, "supports") for eid in run.evidence_ids)
                elif isinstance(run, ResultRun):
                    para_res.append(run.result_id)
            if para_ev or para_res:
                claims_payload.append(
                    {
                        "text": render_section_markdown(
                            SectionDocument(
                                section_id=doc.section_id,
                                section_kind=doc.section_kind,
                                title=doc.title,
                                is_synthetic=doc.is_synthetic,
                                blocks=[block],
                            ),
                            evidence_citations=evidence_citations,
                            result_values=result_values,
                        ).strip()[:500],
                        "type": "original" if para_res and not para_ev else "literature",
                        "verification_state": "verified",
                        "rationale": "Grounded via structured CitationRun/ResultRun references.",
                        "evidence_links": para_ev,
                        "result_links": para_res,
                    }
                )

    content_hash = sha256_json({"ast_sha256": ast_sha, "rendered_markdown": rendered_md})
    display_order = canonical_display_order(doc.section_kind)
    revision_id = repo.record_section_revision_with_claims(
        section_id=doc.section_id,
        kind=doc.section_kind,
        display_order=display_order,
        ast_artifact_id=ast_artifact_id,
        content_hash=content_hash,
        author_kind=author_kind,
        claims=claims_payload,
        expected_revision_id=expected_revision_id,
        check_concurrency=check_concurrency,
        section_status="draft",
    )
    detail = repo.get_section_detail(doc.section_id)
    diff_text, added, removed = compute_markdown_diff(
        repo=repo,
        project_root=project_root,
        current_doc=doc,
        parent_revision_id=detail.get("parent_revision_id"),
        evidence_citations=evidence_citations,
        result_values=result_values,
    )
    return {
        "section_id": doc.section_id,
        "section_kind": doc.section_kind,
        "display_order": display_order,
        "revision_id": revision_id,
        "parent_revision_id": detail.get("parent_revision_id"),
        "content_hash": content_hash,
        "rendered_markdown": rendered_md,
        "diff_unified": diff_text,
        "diff_added_lines": added,
        "diff_removed_lines": removed,
        "document": doc,
    }


def load_section_detail(
    *,
    project_root: Path,
    repo: ProjectRepository,
    section_id: str,
) -> dict[str, Any]:
    detail = repo.get_section_detail(section_id)
    rel = detail.get("ast_relative_path")
    if not rel:
        raise NotFoundError(f"Section '{section_id}' has no persisted AST revision", code="section_ast_missing")
    doc = load_section_ast_by_path(project_root, str(rel))
    ev_ids, _, _ = extract_document_references(doc)
    result_values = _collect_numeric_results(repo)
    try:
        evidence_citations, _, _ = build_verified_bibtex(repo, cited_evidence_ids=set(ev_ids))
    except ValidationError:
        evidence_citations = {eid: f"ev_{eid[:8]}" for eid in ev_ids}
    rendered_md = render_section_markdown(
        doc,
        evidence_citations=evidence_citations,
        result_values=result_values,
    )
    diff_text, added, removed = compute_markdown_diff(
        repo=repo,
        project_root=project_root,
        current_doc=doc,
        parent_revision_id=detail.get("parent_revision_id"),
        evidence_citations=evidence_citations,
        result_values=result_values,
    )
    revisions = repo.list_section_revisions(section_id, limit=20)
    return {
        "section_id": section_id,
        "section_kind": str(detail["kind"]),
        "display_order": int(detail["display_order"]),
        "status": str(detail["status"]),
        "revision_id": str(detail["current_revision_id"]),
        "parent_revision_id": detail.get("parent_revision_id"),
        "content_hash": str(detail["content_hash"]),
        "rendered_markdown": rendered_md,
        "diff_unified": diff_text,
        "diff_added_lines": added,
        "diff_removed_lines": removed,
        "document": doc,
        "revisions": revisions,
    }
