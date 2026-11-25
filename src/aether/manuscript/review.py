"""Independent six-perspective deterministic manuscript peer-review tribunal (STG-17, Ch. 8.3)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from aether.domain.errors import ValidationError
from aether.manuscript.authoring import extract_document_references, load_section_ast_by_path
from aether.manuscript.bibtex import build_verified_bibtex
from aether.manuscript.latex import latex_text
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
from aether.storage.repositories import ProjectRepository

REVIEW_PERSPECTIVES: tuple[str, ...] = (
    "scientific_argument",
    "methodology_reproducibility",
    "statistics",
    "source_claim_support",
    "coherence_language",
    "formatting",
)

_OVERCLAIM_RE = re.compile(
    r"\b(?:100%\s*accurate|proves\s+beyond\s+doubt|completely\s+eliminates|revolutionary|unprecedented|world[- ]first|perfectly\s+predicts)\b",
    re.IGNORECASE,
)
_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME|lorem\s+ipsum)\b|\[insert\s+[^\]]+\]", re.IGNORECASE)
_FACTUAL_ASSERTION_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\bstatistically\s+significant\b|\bp\s*[<=>]\s*0\.\d+|\bprior\s+work\s+shows\b|\bprevious\s+studies\b)",
    re.IGNORECASE,
)


def evaluate_manuscript_findings(
    *,
    project_root: Path,
    repo: ProjectRepository,
) -> list[dict[str, Any]]:
    """Run deterministic 6-perspective scientific audit over all current manuscript sections."""
    sections = repo.list_sections()
    if not sections:
        return []

    findings: list[dict[str, Any]] = []
    ev_rows = {str(r["evidence_id"]): r for r in repo.list_evidence(limit=500)}
    result_rows = {str(r["result_id"]): r for r in repo.list_experiment_results(limit=500)}
    staged_claims = repo.list_staged_claims(limit=200)
    src_rows = {str(r["source_id"]): r for r in repo.list_sources()}
    papers, _ = repo.list_papers(limit=500, offset=0)
    papers_by_id = {p.paper_id: p for p in papers}

    docs: list[tuple[dict[str, Any], SectionDocument]] = []
    has_limitation_block = False
    has_methodology = False

    for sec_row in sections:
        rev_id = sec_row.get("current_revision_id")
        rel = sec_row.get("ast_relative_path")
        if not rev_id or not rel:
            continue
        doc = load_section_ast_by_path(project_root, str(rel))
        docs.append((sec_row, doc))
        if doc.section_kind in {"methodology", "limitations"} or any(
            isinstance(b, LimitationBlock) for b in doc.blocks
        ):
            if any(isinstance(b, LimitationBlock) for b in doc.blocks):
                has_limitation_block = True
        if doc.section_kind == "methodology":
            has_methodology = True

    first_rev_id = str(docs[0][0]["current_revision_id"]) if docs else ""

    # 1. Scientific Argument & Staged Claim checks
    if docs and not has_limitation_block:
        findings.append(
            {
                "section_revision_id": first_rev_id,
                "severity": "major",
                "category": "missing_limitations_disclosure",
                "perspective": "scientific_argument",
                "details": {
                    "perspective": "scientific_argument",
                    "section_id": docs[0][1].section_id,
                    "message": "Manuscript lacks an explicit LimitationBlock scoping experimental and literature bounds.",
                    "remediation": "Add a LimitationBlock in Discussion/Limitations acknowledging cohort and scope boundaries.",
                },
            }
        )

    for sc in staged_claims:
        if sc["verification_state"] in {"unsupported", "contradicted"}:
            findings.append(
                {
                    "section_revision_id": first_rev_id,
                    "severity": "major",
                    "category": "unresolved_staged_claim",
                    "perspective": "scientific_argument",
                    "details": {
                        "perspective": "scientific_argument",
                        "section_id": docs[0][1].section_id if docs else "manuscript",
                        "staged_claim_id": sc["claim_id"],
                        "message": f"Staged claim '{sc['text'][:90]}...' has verification_state='{sc['verification_state']}'.",
                        "remediation": "Qualify or withdraw the claim or ground it with verified evidence before final export.",
                    },
                }
            )

    # 2. Methodology & Reproducibility
    if docs and not has_methodology:
        findings.append(
            {
                "section_revision_id": first_rev_id,
                "severity": "minor",
                "category": "missing_methodology_section",
                "perspective": "methodology_reproducibility",
                "details": {
                    "perspective": "methodology_reproducibility",
                    "section_id": docs[0][1].section_id,
                    "message": "No dedicated methodology section recorded; ensure experimental setup and datasets are documented.",
                    "remediation": "Author a Methodology section referencing datasets and deterministic recipes.",
                },
            }
        )

    # Per-section inspections across remaining perspectives
    for sec_row, doc in docs:
        rev_id = str(sec_row["current_revision_id"])
        ev_ids, res_ids, fig_ids = extract_document_references(doc)

        # 3. Statistics & Synthetic Disclosure
        for rid in res_ids:
            r_row = result_rows.get(rid)
            if r_row is None:
                findings.append(
                    {
                        "section_revision_id": rev_id,
                        "severity": "critical",
                        "category": "missing_result_record",
                        "perspective": "statistics",
                        "details": {
                            "perspective": "statistics",
                            "section_id": doc.section_id,
                            "result_id": rid,
                            "message": f"ResultRun '{rid}' is missing from SQLite results table.",
                            "remediation": "Replace with a valid persisted experiment result ID.",
                        },
                    }
                )
            else:
                lims = [str(x).lower() for x in json.loads(str(r_row["limitations_json"]))]
                if any("synthetic" in x for x in lims) and not doc.is_synthetic:
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "major",
                            "category": "undisclosed_synthetic_result",
                            "perspective": "statistics",
                            "details": {
                                "perspective": "statistics",
                                "section_id": doc.section_id,
                                "result_id": rid,
                                "message": f"Section cites synthetic fixture result '{rid}' without setting section is_synthetic=true.",
                                "remediation": "Set is_synthetic=true on the section or replace with physical experiment results.",
                            },
                        }
                    )

        # 4. Source-Claim Support & Retraction Audit
        for block in doc.blocks:
            if isinstance(block, Paragraph):
                plain = "".join(r.text for r in block.runs if isinstance(r, TextRun))
                has_grounding = any(isinstance(r, (CitationRun, ResultRun)) for r in block.runs)

                if _OVERCLAIM_RE.search(plain):
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "major",
                            "category": "unqualified_overclaim",
                            "perspective": "scientific_argument",
                            "details": {
                                "perspective": "scientific_argument",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": f"Overclaim wording detected in block '{block.block_id}'.",
                                "remediation": "Replace absolute/superlative phrasing with calibrated scientific wording.",
                            },
                        }
                    )

                if _PLACEHOLDER_RE.search(plain):
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "critical",
                            "category": "unfinished_placeholder",
                            "perspective": "coherence_language",
                            "details": {
                                "perspective": "coherence_language",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": f"Draft placeholder token found in block '{block.block_id}'.",
                                "remediation": "Replace placeholder tokens with final verified prose.",
                            },
                        }
                    )

                if _FACTUAL_ASSERTION_RE.search(plain) and not has_grounding:
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "critical",
                            "category": "ungrounded_factual_assertion",
                            "perspective": "source_claim_support",
                            "details": {
                                "perspective": "source_claim_support",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": f"Quantitative or literature assertion in '{block.block_id}' lacks a CitationRun or ResultRun.",
                                "remediation": "Bind quantitative figures to a ResultRun or prior-work claims to a CitationRun.",
                            },
                        }
                    )

                # Inspect prose LaTeX safety
                try:
                    latex_text(plain)
                except ValidationError as exc:
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "critical",
                            "category": "unsafe_latex_content",
                            "perspective": "formatting",
                            "details": {
                                "perspective": "formatting",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": exc.message,
                                "remediation": "Remove raw TeX control primitives from manuscript prose.",
                            },
                        }
                    )

            elif isinstance(block, Heading):
                if _PLACEHOLDER_RE.search(block.text):
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "major",
                            "category": "placeholder_heading",
                            "perspective": "coherence_language",
                            "details": {
                                "perspective": "coherence_language",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": f"Heading '{block.text}' contains unresolved placeholder text.",
                                "remediation": "Provide a final descriptive heading.",
                            },
                        }
                    )

            elif isinstance(block, FigureRefBlock):
                art = repo.get_artifact(block.artifact_id)
                if art is None:
                    findings.append(
                        {
                            "section_revision_id": rev_id,
                            "severity": "critical",
                            "category": "missing_figure_artifact",
                            "perspective": "formatting",
                            "details": {
                                "perspective": "formatting",
                                "section_id": doc.section_id,
                                "block_id": block.block_id,
                                "message": f"Referenced figure artifact '{block.artifact_id}' not found.",
                                "remediation": "Regenerate figure via Experiment Metrics chart builder.",
                            },
                        }
                    )
            elif isinstance(block, TableRefBlock):
                for row in block.rows:
                    if len(row) != len(block.headers):
                        findings.append(
                            {
                                "section_revision_id": rev_id,
                                "severity": "major",
                                "category": "malformed_table_columns",
                                "perspective": "formatting",
                                "details": {
                                    "perspective": "formatting",
                                    "section_id": doc.section_id,
                                    "block_id": block.block_id,
                                    "message": f"Table '{block.label}' has misaligned row columns.",
                                    "remediation": "Ensure all table rows match header column count.",
                                },
                            }
                        )

        # Verify citations in section
        for eid in ev_ids:
            ev = ev_rows.get(eid)
            if ev is None or ev["status"] != "span_verified":
                findings.append(
                    {
                        "section_revision_id": rev_id,
                        "severity": "critical",
                        "category": "unverified_citation",
                        "perspective": "source_claim_support",
                        "details": {
                            "perspective": "source_claim_support",
                            "section_id": doc.section_id,
                            "evidence_id": eid,
                            "message": f"Cited evidence '{eid}' is absent or not span_verified.",
                            "remediation": "Use only verified Evidence Atlas spans.",
                        },
                    }
                )
            else:
                src = src_rows.get(str(ev["source_id"]))
                pid = str(src["paper_id"]) if src and src.get("paper_id") else None
                if pid and pid in papers_by_id:
                    p = papers_by_id[pid]
                    if p.status == "retracted_excluded" and not p.retraction_override_reason:
                        findings.append(
                            {
                                "section_revision_id": rev_id,
                                "severity": "critical",
                                "category": "retracted_citation",
                                "perspective": "source_claim_support",
                                "details": {
                                    "perspective": "source_claim_support",
                                    "section_id": doc.section_id,
                                    "paper_id": p.paper_id,
                                    "message": f"Section cites excluded retracted paper '{p.display_title}'.",
                                    "remediation": "Remove citation or document an explicit scientific override.",
                                },
                            }
                        )
        # Validate BibTeX rendering for this section
        if ev_ids:
            try:
                build_verified_bibtex(repo, cited_evidence_ids=set(ev_ids))
            except ValidationError as exc:
                findings.append(
                    {
                        "section_revision_id": rev_id,
                        "severity": "critical",
                        "category": "bibtex_validation_failed",
                        "perspective": "formatting",
                        "details": {
                            "perspective": "formatting",
                            "section_id": doc.section_id,
                            "message": exc.message,
                            "remediation": "Fix invalid citation references.",
                        },
                    }
                )

    return findings


def run_six_perspective_review(
    *,
    project_root: Path,
    repo: ProjectRepository,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Execute 6-perspective peer review, persist review_issues in SQLite, and compute export readiness."""
    target_run_id = run_id or repo.ensure_manuscript_run()
    manuscript_hash = repo.compute_current_manuscript_hash()
    raw_findings = evaluate_manuscript_findings(project_root=project_root, repo=repo)
    recorded = repo.record_review_issues(run_id=target_run_id, issues=raw_findings)

    blocking = [i for i in recorded if i["status"] == "open" and i["severity"] in {"critical", "major"}]
    return {
        "run_id": target_run_id,
        "manuscript_hash": manuscript_hash,
        "perspectives_evaluated": list(REVIEW_PERSPECTIVES),
        "issues": recorded,
        "open_blocking_count": len(blocking),
        "ready_for_final_approval": len(blocking) == 0 and bool(repo.list_sections()),
    }
