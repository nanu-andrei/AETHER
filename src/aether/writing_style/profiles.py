"""Rhetorical move analysis, descriptive median/IQR metrics, StylePattern aggregation, and WritingProfile approval (Ch. 37)."""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path
from typing import Any, Literal, cast

import pymupdf

from aether.domain.errors import NotFoundError, StaleApprovalError, ValidationError
from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ApprovalRecord, ArtifactRecord
from aether.domain.statuses import ApprovalKind
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.writing_style.selection import list_exemplars

MoveRole = Literal[
    "context",
    "gap",
    "question",
    "challenge",
    "method",
    "rationale",
    "contribution",
    "evaluation_setup",
    "result",
    "interpretation",
    "limitation",
    "transition",
    "other",
]

_REF_HEADER_RE = re.compile(r"^\s*(?:\d+\.?\s*)?(?:references|bibliography|acknowledg(?:e)?ments)\b", re.IGNORECASE)
_SECTION_ROLE_HINTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("abstract", re.compile(r"\babstract\b", re.I)),
    ("introduction", re.compile(r"\b(?:1\.?\s*)?introduction\b", re.I)),
    ("related_work", re.compile(r"\brelated\s+work\b|\bbackground\b", re.I)),
    ("methodology", re.compile(r"\b(?:method(?:ology)?|system\s+design|architecture|model|approach)\b", re.I)),
    ("experimental_setup", re.compile(r"\b(?:experimental?\s+setup|implementation|dataset|testbed|evaluation\s+protocol)\b", re.I)),
    ("results", re.compile(r"\b(?:evaluation|results?|performance|ablation)\b", re.I)),
    ("discussion", re.compile(r"\bdiscussion\b", re.I)),
    ("limitations", re.compile(r"\blimitations?\b|\bthreats\s+to\s+validity\b", re.I)),
    ("conclusion", re.compile(r"\bconclusion(?:s)?\b|\bsummary\b", re.I)),
)


def _classify_move_role(paragraph: str, section_role: str) -> tuple[MoveRole, str]:
    low = paragraph.lower()
    if any(k in low for k in ("limitation", "threat", "cannot establish", "scoped to", "fail when")):
        return "limitation", "Explicitly bounds failure cases, external validity, and scope constraints."
    if any(k in low for k in ("however", "nevertheless", "existing methods", "lack ", "remains challenging", "bottleneck")):
        return "gap", "Identifies a concrete gap or limitation in prior approaches."
    if any(k in low for k in ("we propose", "this paper presents", "our contributions", "in this work")):
        return "contribution", "States bounded technical contributions linked to the targeted bottleneck."
    if any(k in low for k in ("testbed", "dataset", "baseline", "split", "hyperparameter", "sampling rate", "ground truth")):
        return "evaluation_setup", "Details dataset composition, ground truth, and comparator baselines."
    if any(k in low for k in ("achieves", "f1", "accuracy", "latency", "p-value", "confidence interval", "%", "mae", "rmse")):
        return "result", "Reports quantitative outcomes with units and comparison baselines."
    if any(k in low for k in ("suggests", "indicates", "explains", "plausible", "mechanism")):
        return "interpretation", "Interprets observed measurements separately from speculative generalization."
    if any(k in low for k in ("equation", "algorithm", "pipeline", "step ", "architecture", "module")):
        return "method", "Formulates algorithmic steps, inputs/outputs, or system design."
    if any(k in low for k in ("because", "since", "motivated by", "in order to", "rationale")):
        return "rationale", "Justifies architectural or experimental design choices."
    if section_role == "introduction":
        return "context", "Establishes domain problem framing prior to technical challenges."
    return "transition", "Maintains section progression across analytical paragraphs."


def _classify_section_role(text: str, current_role: str) -> str:
    first_line = text.splitlines()[0].strip() if text.strip() else ""
    if len(first_line) <= 80:
        for role, pat in _SECTION_ROLE_HINTS:
            if pat.search(first_line):
                return role
    return current_role


def extract_exemplar_observations(
    *,
    project_root: Path,
    repo: ProjectRepository,
    exemplar: dict[str, Any],
) -> dict[str, Any]:
    """Extract paragraph rhetorical roles & descriptive word/sentence statistics strictly offline."""
    if int(exemplar["local_processing_allowed"]) != 1 or not exemplar.get("source_id"):
        raise ValidationError("Exemplar lacks local processing permission or source file.", code="exemplar_processing_blocked")

    src = repo.get_source(str(exemplar["source_id"]))
    pdf_path = safe_resolve_under(project_root, str(src.relative_path))
    sentence_lengths: list[int] = []
    metric_unit_paragraphs = 0
    citation_paragraphs = 0
    observations: list[dict[str, Any]] = []
    current_role = "introduction"
    in_references = False

    with cast(Any, pymupdf).open(str(pdf_path)) as doc:
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            raw_blocks = page.get_text("blocks", sort=True)
            block_texts: list[str] = []
            for blk in raw_blocks:
                txt = str(blk[4]).strip() if len(blk) >= 5 else ""
                if txt:
                    block_texts.append(txt)
            if not block_texts:
                text = str(page.get_text("text") or "")
                block_texts = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
            for p_idx, para in enumerate(block_texts):
                first_line = para.splitlines()[0].strip()
                if _REF_HEADER_RE.match(first_line):
                    in_references = True
                    break
                if in_references:
                    continue
                current_role = _classify_section_role(para, current_role)
                if len(para) < 40:
                    continue
                sents = [s.strip() for s in re.split(r"[.!?]+", para) if len(s.strip()) >= 10]
                for s in sents:
                    words = re.findall(r"\b\w+\b", s)
                    if words:
                        sentence_lengths.append(len(words))
                if re.search(r"\b(?:\d+(?:\.\d+)?%|\d+\s*(?:ms|hz|ghz|db|mb|sec|s))\b", para, re.I):
                    metric_unit_paragraphs += 1
                if re.search(r"\[\d+(?:\s*,\s*\d+)*\]|\([A-Z][a-z]+\s+et\s+al\.", para):
                    citation_paragraphs += 1

                move_role, abstract_desc = _classify_move_role(para, current_role)
                observations.append(
                    {
                        "observation_id": new_uuid(),
                        "exemplar_id": str(exemplar["exemplar_id"]),
                        "section_id": current_role,
                        "paragraph_id": f"p{page_idx + 1}_{p_idx + 1}",
                        "page": page_idx + 1,
                        "role": move_role,
                        # Abstract non-verbatim description ONLY (zero raw prose stored)
                        "abstract_description": f"[{current_role}] {abstract_desc}",
                        "confidence": 0.78,
                    }
                )

    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute("DELETE FROM move_observations WHERE exemplar_id = ?", (str(exemplar["exemplar_id"]),))
        now_iso = utc_now_iso()
        for obs in observations:
            conn.execute(
                """
                INSERT INTO move_observations(
                    observation_id, exemplar_id, section_id, paragraph_id, page,
                    role, abstract_description, confidence, parser_version, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pymupdf-style-v1', ?)
                """,
                (
                    obs["observation_id"],
                    obs["exemplar_id"],
                    obs["section_id"],
                    obs["paragraph_id"],
                    obs["page"],
                    obs["role"],
                    obs["abstract_description"],
                    obs["confidence"],
                    now_iso,
                ),
            )

    med_len = float(statistics.median(sentence_lengths)) if sentence_lengths else 0.0
    if len(sentence_lengths) >= 4:
        qs = statistics.quantiles(sentence_lengths, n=4)
        iqr_len = float(qs[2] - qs[0])
    else:
        iqr_len = 0.0

    return {
        "exemplar_id": str(exemplar["exemplar_id"]),
        "observation_count": len(observations),
        "median_sentence_words": round(med_len, 2),
        "iqr_sentence_words": round(iqr_len, 2),
        "metric_unit_paragraphs": metric_unit_paragraphs,
        "citation_paragraphs": citation_paragraphs,
    }


def build_style_patterns_and_profile(
    *,
    project_root: Path,
    repo: ProjectRepository,
    article_type: str = "systems_research",
    ranking_snapshot_id: str = "ICORE2026",
    allow_limited: bool = True,
) -> dict[str, Any]:
    """Profile eligible exemplars, synthesize non-verbatim StylePatterns, and propose WritingProfile approval."""
    eligible = [
        e for e in list_exemplars(repo, eligible_only=True) if str(e["ranking_snapshot_id"]) == ranking_snapshot_id
    ]
    preferred_count = sum(1 for e in eligible if str(e["rank"]) in {"A*", "A"})

    if not eligible and not allow_limited:
        raise ValidationError("Zero eligible ranked exemplars available for style profiling.", code="no_eligible_exemplars")

    if len(eligible) >= 5 and preferred_count >= 3:
        calibration_state: Literal["calibrated", "limited", "uncalibrated"] = "calibrated"
    elif len(eligible) >= 1:
        calibration_state = "limited"
    else:
        calibration_state = "uncalibrated"

    per_exemplar_metrics: list[dict[str, Any]] = []
    for ex in eligible:
        per_exemplar_metrics.append(extract_exemplar_observations(project_root=project_root, repo=repo, exemplar=ex))

    with db_session(repo.db_path) as conn:
        obs_rows = [dict(r) for r in conn.execute("SELECT * FROM move_observations").fetchall()]

    by_section: dict[str, list[dict[str, Any]]] = {}
    for o in obs_rows:
        by_section.setdefault(str(o["section_id"]), []).append(o)

    patterns: list[dict[str, Any]] = []
    now_iso = utc_now_iso()
    for sec_role, items in sorted(by_section.items()):
        supporting_exemplars = sorted({str(i["exemplar_id"]) for i in items})
        ordered_moves: list[str] = []
        for i in items:
            r = str(i["role"])
            if not ordered_moves or ordered_moves[-1] != r:
                ordered_moves.append(r)
        ordered_moves = ordered_moves[:8]
        multi_source = len(supporting_exemplars) >= 3
        rec = (
            f"For {sec_role.replace('_', ' ')}: progress cleanly through {', '.join(ordered_moves[:5])}, "
            f"anchoring claims to verified span/metric locators without unqualified superlatives."
        )
        if not multi_source:
            rec += f" [Single/limited support from {len(supporting_exemplars)} exemplar(s) — optional guidance only.]"
        patterns.append(
            {
                "pattern_id": f"pat-{sec_role}",
                "version": 1,
                "article_type": article_type,
                "section_role": sec_role,
                "ordered_moves": ordered_moves,
                "recommendation": rec,
                "counterexamples": [
                    "Avoid sweeping 'revolutionary' or '100% accurate' claims without denominator/bounds."
                ],
                "eligible_exemplar_ids": supporting_exemplars,
                "status": "verified" if multi_source else "proposed",
            }
        )

    if not patterns:
        # Honest uncalibrated generic baseline guidance
        patterns.append(
            {
                "pattern_id": "pat-generic-baseline",
                "version": 1,
                "article_type": article_type,
                "section_role": "results",
                "ordered_moves": ["evaluation_setup", "result", "interpretation", "limitation"],
                "recommendation": "Uncalibrated baseline structure: state evaluation protocol, report measured metrics with units/uncertainty, interpret cautiously, and add LimitationBlock.",
                "counterexamples": ["Do not claim ranked venue parity without verified exemplars."],
                "eligible_exemplar_ids": [],
                "status": "proposed",
            }
        )

    profile_payload = {
        "article_type": article_type,
        "ranking_snapshot_id": ranking_snapshot_id,
        "calibration_state": calibration_state,
        "eligible_exemplar_count": len(eligible),
        "preferred_rank_count": preferred_count,
        "per_exemplar_metrics": per_exemplar_metrics,
        "raw_example_prose_included": False,
    }
    playbook_lines = [
        f"# Writing Playbook ({article_type} · {calibration_state.upper()})",
        "",
        f"Calibration: `{calibration_state}` ({len(eligible)} eligible exemplars, {preferred_count} A/A*, snapshot `{ranking_snapshot_id}`).",
        "All patterns below are abstracted transferable guides with zero verbatim exemplar prose.",
        "",
    ]
    for pat in patterns:
        playbook_lines.append(f"## {pat['section_role']} (`{pat['pattern_id']}`)")
        playbook_lines.append(f"- Ordered moves: `{', '.join(pat['ordered_moves'])}`")
        playbook_lines.append(f"- Guidance: {pat['recommendation']}")
        playbook_lines.append("")

    blobs_root = project_root / "sources" / "blobs"
    prof_bytes = json.dumps(profile_payload, indent=2, sort_keys=True).encode("utf-8")
    pat_bytes = json.dumps(patterns, indent=2, sort_keys=True).encode("utf-8")
    pb_bytes = "\n".join(playbook_lines).encode("utf-8")

    prof_sha, _ = put_blob_bytes(blobs_root, prof_bytes)
    pat_sha, _ = put_blob_bytes(blobs_root, pat_bytes)
    pb_sha, _ = put_blob_bytes(blobs_root, pb_bytes)

    prof_art = new_uuid()
    pat_art = new_uuid()
    pb_art = new_uuid()
    for aid, kind, sha, sz in (
        (prof_art, "observed_style_profile", prof_sha, len(prof_bytes)),
        (pat_art, "style_pattern_registry", pat_sha, len(pat_bytes)),
        (pb_art, "writing_playbook", pb_sha, len(pb_bytes)),
    ):
        repo.register_artifact(
            ArtifactRecord(
                artifact_id=aid,
                kind=kind,
                relative_path=f"sources/blobs/{sha[:2]}/{sha}",
                sha256=sha,
                bytes=sz,
                schema_version=1,
                producer_stage="AUX-04",
                created_at=utc_now(),
            )
        )

    profile_hash = sha256_json({"profile": profile_payload, "patterns": patterns})
    with db_session(repo.db_path) as conn:
        existing_prof = conn.execute(
            "SELECT * FROM style_profiles WHERE profile_hash = ?",
            (profile_hash,),
        ).fetchone()
    if existing_prof is not None and str(existing_prof["status"]) != "stale":
        return {
            "profile_version_id": str(existing_prof["profile_version_id"]),
            "profile_hash": profile_hash,
            "calibration_state": str(existing_prof["calibration_state"]),
            "eligible_exemplar_count": len(eligible),
            "preferred_rank_count": preferred_count,
            "pattern_count": len(patterns),
            "approval_id": str(existing_prof["approval_id"]) if existing_prof["approval_id"] else None,
            "status": str(existing_prof["status"]),
            "patterns": patterns,
        }

    profile_version_id = f"sp-{new_uuid()[:10]}"
    run_id = repo.ensure_manuscript_run()
    app_rec = repo.create_or_get_pending_approval(
        run_id=run_id,
        kind=ApprovalKind.STYLE_PROFILE,
        target_hash=profile_hash,
    )

    with db_session(repo.db_path, immediate=True) as conn:
        for pat in patterns:
            cur = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS max_v FROM style_patterns WHERE article_type = ? AND section_role = ?",
                (pat["article_type"], pat["section_role"]),
            ).fetchone()
            next_v = int(cur["max_v"]) + 1 if cur else 1
            versioned_pid = f"{pat['pattern_id']}-v{next_v}"
            conn.execute(
                """
                INSERT INTO style_patterns(
                    pattern_id, version, article_type, section_role, ordered_moves_json,
                    recommendation, counterexamples_json, eligible_exemplar_ids_json, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    versioned_pid,
                    next_v,
                    pat["article_type"],
                    pat["section_role"],
                    json.dumps(pat["ordered_moves"]),
                    pat["recommendation"],
                    json.dumps(pat["counterexamples"]),
                    json.dumps(pat["eligible_exemplar_ids"]),
                    pat["status"],
                    now_iso,
                ),
            )
        conn.execute(
            """
            INSERT INTO style_profiles(
                profile_version_id, parent_profile_id, ranking_snapshot_id, article_type,
                calibration_state, profile_artifact_id, pattern_registry_artifact_id,
                playbook_artifact_id, profile_hash, approval_id, status, created_at
            )
            VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)
            """,
            (
                profile_version_id,
                ranking_snapshot_id,
                article_type,
                calibration_state,
                prof_art,
                pat_art,
                pb_art,
                profile_hash,
                app_rec.approval_id,
                now_iso,
            ),
        )

    return {
        "profile_version_id": profile_version_id,
        "profile_hash": profile_hash,
        "calibration_state": calibration_state,
        "eligible_exemplar_count": len(eligible),
        "preferred_rank_count": preferred_count,
        "pattern_count": len(patterns),
        "approval_id": app_rec.approval_id,
        "status": "proposed",
        "patterns": patterns,
    }


def decide_style_profile_approval(
    *,
    repo: ProjectRepository,
    profile_version_id: str,
    decision: Literal["approved", "rejected"],
    expected_profile_hash: str,
    note: str | None = None,
) -> ApprovalRecord:
    """Bind human approval to exact WritingProfile hash before activating abstracted style patterns."""
    with db_session(repo.db_path) as conn:
        row = conn.execute("SELECT * FROM style_profiles WHERE profile_version_id = ?", (profile_version_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"StyleProfile '{profile_version_id}' not found", code="style_profile_not_found")
    if str(row["profile_hash"]) != expected_profile_hash:
        raise StaleApprovalError(
            "WritingProfile hash does not match current profile content.",
            current_target_hash=str(row["profile_hash"]),
        )
    run_id = repo.ensure_manuscript_run()
    app_id = str(row["approval_id"]) if row["approval_id"] else repo.create_or_get_pending_approval(
        run_id=run_id, kind=ApprovalKind.STYLE_PROFILE, target_hash=str(row["profile_hash"])
    ).approval_id
    decided = repo.decide_approval(
        run_id=run_id,
        approval_id=app_id,
        decision=decision,
        expected_target_hash=expected_profile_hash,
        note=note,
    )
    new_status = "active" if decision == "approved" else "rejected"
    with db_session(repo.db_path, immediate=True) as conn:
        if decision == "approved":
            conn.execute(
                "UPDATE style_profiles SET status = 'stale' WHERE status = 'active' AND profile_version_id != ?",
                (profile_version_id,),
            )
            conn.execute("UPDATE style_patterns SET status = 'active' WHERE status IN ('proposed', 'verified')")
        conn.execute(
            "UPDATE style_profiles SET status = ? WHERE profile_version_id = ?",
            (new_status, profile_version_id),
        )
    return decided


def list_style_profiles(repo: ProjectRepository) -> list[dict[str, Any]]:
    with db_session(repo.db_path) as conn:
        rows = conn.execute("SELECT * FROM style_profiles ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]
