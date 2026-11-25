"""Weighted 7-category 0-4 publication quality review with non-negotiable scientific hard failures (Ch. 39.1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aether.domain.ids import new_uuid, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.manuscript.review import evaluate_manuscript_findings
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository
from aether.writing_style.originality import run_originality_check
from aether.writing_style.profiles import list_style_profiles

RUBRIC_WEIGHTS: dict[str, int] = {
    "problem_framing": 15,
    "argument_coherence": 15,
    "methodological_transparency": 20,
    "evidence_precision": 20,
    "experimental_reporting": 15,
    "original_prose_concision": 10,
    "venue_formatting": 5,
}


def run_style_review(
    *,
    project_root: Path,
    repo: ProjectRepository,
    profile_version_id: str | None = None,
) -> dict[str, Any]:
    """Score manuscript across 7 weighted dimensions (0-4) and enforce hard scientific & originality gates."""
    sections = repo.list_sections()
    manuscript_hash = repo.compute_current_manuscript_hash()
    run_id = repo.ensure_manuscript_run()

    profiles = list_style_profiles(repo)
    chosen_prof = None
    if profile_version_id:
        chosen_prof = next((p for p in profiles if str(p["profile_version_id"]) == profile_version_id), None)
    if chosen_prof is None:
        chosen_prof = next((p for p in profiles if str(p["status"]) == "active"), None) or (profiles[0] if profiles else None)
    eff_profile_id = str(chosen_prof["profile_version_id"]) if chosen_prof else "none"

    sci_findings = evaluate_manuscript_findings(project_root=project_root, repo=repo)
    orig = run_originality_check(project_root=project_root, repo=repo)

    critical_count = sum(1 for f in sci_findings if f["severity"] == "critical")
    major_count = sum(1 for f in sci_findings if f["severity"] == "major")
    has_methodology = any(str(s["kind"]) == "methodology" for s in sections)
    has_results = any(str(s["kind"]) == "results" for s in sections)

    scores: dict[str, int] = {
        "problem_framing": 3 if sections else 0,
        "argument_coherence": 4 if len(sections) >= 2 else (2 if sections else 0),
        "methodological_transparency": 4 if has_methodology else 2,
        "evidence_precision": 0 if critical_count > 0 else (2 if major_count > 0 else 4),
        "experimental_reporting": 4 if has_results and critical_count == 0 else (2 if has_results else 1),
        "original_prose_concision": 0 if orig["status"] == "flagged_needs_review" else 4,
        "venue_formatting": 3 if critical_count == 0 else 1,
    }

    weighted_sum = sum((scores[cat] / 4.0) * w for cat, w in RUBRIC_WEIGHTS.items())
    total_score = round(weighted_sum, 2)
    hard_failure = bool(
        critical_count > 0
        or orig["status"] == "flagged_needs_review"
        or any(f["category"] in {"undisclosed_synthetic_result", "retracted_citation", "ungrounded_factual_assertion"} for f in sci_findings)
    )

    report = {
        "manuscript_hash": manuscript_hash,
        "profile_version_id": eff_profile_id,
        "rubric_scores": scores,
        "rubric_weights": RUBRIC_WEIGHTS,
        "rubric_total_score": total_score,
        "meets_target_85": total_score >= 85.0 and all(v >= 3 for v in scores.values()) and not hard_failure,
        "hard_failure": hard_failure,
        "originality_status": orig["status"],
        "originality_matches_count": len(orig["matches"]),
        "scientific_findings_count": len(sci_findings),
        "reviewed_at": utc_now_iso(),
    }
    raw = json.dumps(report, indent=2, sort_keys=True).encode("utf-8")
    sha, _ = put_blob_bytes(project_root / "sources" / "blobs", raw)
    art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind="style_review_report",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(raw),
            schema_version=1,
            producer_stage="AUX-05",
            created_at=utc_now(),
        )
    )
    style_review_id = new_uuid()
    first_rev_id = str(sections[0]["current_revision_id"]) if sections else None
    if first_rev_id and chosen_prof is not None:
        with db_session(repo.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO style_reviews(
                    style_review_id, run_id, section_revision_id, profile_version_id,
                    manuscript_hash, report_artifact_id, rubric_total_score, hard_failure, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    style_review_id,
                    run_id,
                    first_rev_id,
                    eff_profile_id,
                    manuscript_hash,
                    art_id,
                    total_score,
                    1 if hard_failure else 0,
                    utc_now_iso(),
                ),
            )
    return {"style_review_id": style_review_id, **report}
