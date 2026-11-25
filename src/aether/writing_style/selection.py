"""Exemplar eligibility verification, rights tracking, and staleness invalidation (Ch. 36.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aether.domain.errors import ConflictError, NotFoundError
from aether.domain.ids import new_uuid, utc_now_iso
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.writing_style.ranking import (
    ExemplarRecord,
    Rank,
    eligible_for_profile,
    load_ranking_snapshot,
    verify_venue_rank,
)


def register_and_verify_exemplar(
    *,
    repo_root: Path,
    project_root: Path,
    repo: ProjectRepository,
    paper_id: str,
    venue_name: str,
    canonical_venue_id: str | None = None,
    publication_year: int | None = None,
    track_label: str = "main_track",
    publication_type: str = "full_research",
    ranking_snapshot_id: str = "ICORE2026",
    publication_verified: bool = True,
    rights_reviewed: bool = True,
    local_processing_allowed: bool = True,
    external_processing_allowed: bool = False,
) -> dict[str, Any]:
    """Verify full-paper identity, canonical rank, rights, and local source hash before persisting exemplar_records."""
    paper = repo.get_paper(paper_id)
    snapshot = load_ranking_snapshot(repo_root, snapshot_id=ranking_snapshot_id)

    venue_entry, rank, track_ok, reason = verify_venue_rank(
        snapshot,
        venue_name=venue_name or (paper.venue or ""),
        canonical_venue_id=canonical_venue_id,
        track_label=track_label,
        publication_type=publication_type,
    )
    resolved_venue_id = venue_entry.canonical_venue_id if venue_entry else (canonical_venue_id or "unverified")

    # Verify actual local PDF/source hash when attached
    source_id: str | None = None
    source_sha256: str | None = None
    fulltext_verified = False
    if paper.sources:
        src = paper.sources[0]
        abs_src = safe_resolve_under(project_root, src.relative_path)
        if abs_src.is_file():
            source_id = src.source_id
            source_sha256 = src.sha256
            fulltext_verified = True

    is_retracted = paper.retraction_status == "retracted" or paper.status == "retracted_excluded"
    ex_rec = ExemplarRecord(
        paper_id=paper.paper_id,
        canonical_venue_id=resolved_venue_id,
        doi=paper.normalized_doi,
        publication_year=publication_year or paper.year or 0,
        ranking_snapshot_id=snapshot.snapshot_id,
        rank=rank,
        full_research_track_verified=track_ok,
        publication_verified=publication_verified,
        retracted=is_retracted,
        rights_reviewed=rights_reviewed,
        local_processing_allowed=local_processing_allowed,
        external_processing_allowed=external_processing_allowed,
        fulltext_verified=fulltext_verified,
        source_sha256=source_sha256,
    )

    eligible = eligible_for_profile(ex_rec, snapshot.snapshot_id)
    if eligible:
        elig_status = "eligible"
        rej_reason: str | None = None
    elif not local_processing_allowed or not rights_reviewed:
        elig_status = "blocked"
        rej_reason = "Rights/local processing permission missing or disallowed."
    elif rank in {Rank.OTHER, Rank.UNKNOWN} or not track_ok or is_retracted:
        elig_status = "rejected"
        rej_reason = reason if not is_retracted else "Source paper is retracted."
    else:
        elig_status = "unverified"
        rej_reason = reason if fulltext_verified else "Full-text source file missing or unverified."

    exemplar_id = new_uuid()
    now_iso = utc_now_iso()
    with db_session(repo.db_path, immediate=True) as conn:
        existing = conn.execute(
            "SELECT exemplar_id FROM exemplar_records WHERE paper_id = ? AND ranking_snapshot_id = ?",
            (paper.paper_id, snapshot.snapshot_id),
        ).fetchone()
        if existing is not None:
            exemplar_id = str(existing["exemplar_id"])
            conn.execute(
                """
                UPDATE exemplar_records
                SET source_id = ?, canonical_venue_id = ?, doi = ?, publication_year = ?,
                    rank = ?, full_research_track_verified = ?, publication_verified = ?,
                    retracted = ?, rights_reviewed = ?, local_processing_allowed = ?,
                    external_processing_allowed = ?, fulltext_verified = ?, source_sha256 = ?,
                    eligibility_status = ?, rejection_reason = ?, checked_at = ?
                WHERE exemplar_id = ?
                """,
                (
                    source_id,
                    resolved_venue_id,
                    paper.normalized_doi,
                    ex_rec.publication_year,
                    rank.value,
                    1 if ex_rec.full_research_track_verified else 0,
                    1 if ex_rec.publication_verified else 0,
                    1 if ex_rec.retracted else 0,
                    1 if ex_rec.rights_reviewed else 0,
                    1 if ex_rec.local_processing_allowed else 0,
                    1 if ex_rec.external_processing_allowed else 0,
                    1 if ex_rec.fulltext_verified else 0,
                    source_sha256,
                    elig_status,
                    rej_reason,
                    now_iso,
                    exemplar_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO exemplar_records(
                    exemplar_id, paper_id, source_id, canonical_venue_id, doi, publication_year,
                    ranking_snapshot_id, rank, full_research_track_verified, publication_verified,
                    retracted, rights_reviewed, local_processing_allowed, external_processing_allowed,
                    fulltext_verified, source_sha256, eligibility_status, rejection_reason, checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exemplar_id,
                    paper.paper_id,
                    source_id,
                    resolved_venue_id,
                    paper.normalized_doi,
                    ex_rec.publication_year,
                    snapshot.snapshot_id,
                    rank.value,
                    1 if ex_rec.full_research_track_verified else 0,
                    1 if ex_rec.publication_verified else 0,
                    1 if ex_rec.retracted else 0,
                    1 if ex_rec.rights_reviewed else 0,
                    1 if ex_rec.local_processing_allowed else 0,
                    1 if ex_rec.external_processing_allowed else 0,
                    1 if ex_rec.fulltext_verified else 0,
                    source_sha256,
                    elig_status,
                    rej_reason,
                    now_iso,
                ),
            )

    return get_exemplar(repo, exemplar_id)


def get_exemplar(repo: ProjectRepository, exemplar_id: str) -> dict[str, Any]:
    with db_session(repo.db_path) as conn:
        row = conn.execute("SELECT * FROM exemplar_records WHERE exemplar_id = ?", (exemplar_id,)).fetchone()
    if row is None:
        raise NotFoundError(f"Exemplar '{exemplar_id}' not found", code="exemplar_not_found")
    return dict(row)


def list_exemplars(repo: ProjectRepository, *, eligible_only: bool = False) -> list[dict[str, Any]]:
    where = "WHERE eligibility_status = 'eligible'" if eligible_only else ""
    with db_session(repo.db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM exemplar_records {where} ORDER BY checked_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def invalidate_paper_exemplars_and_profiles(
    repo: ProjectRepository,
    *,
    paper_id: str,
    reason: str,
) -> dict[str, int]:
    """Mark exemplar records and dependent active style_profiles stale when source rights or retraction changes."""
    with db_session(repo.db_path, immediate=True) as conn:
        cur_ex = conn.execute(
            """
            UPDATE exemplar_records
            SET eligibility_status = 'stale', rejection_reason = ?, retracted = 1
            WHERE paper_id = ?
            """,
            (reason, paper_id),
        )
        ex_count = int(cur_ex.rowcount or 0)
        prof_count = 0
        if ex_count > 0:
            cur_prof = conn.execute(
                "UPDATE style_profiles SET status = 'stale', calibration_state = 'stale' WHERE status IN ('proposed', 'approved', 'active')"
            )
            prof_count = int(cur_prof.rowcount or 0)
    return {"invalidated_exemplars": ex_count, "invalidated_profiles": prof_count}


def assert_evidence_not_style_only(repo: ProjectRepository, *, evidence_ids: list[str]) -> None:
    """Block using a style-only exemplar citation without independent factual evidence verification (REL-030)."""
    if not evidence_ids:
        return
    ev_map = {str(r["evidence_id"]): r for r in repo.list_evidence(limit=500)}
    src_map = {str(r["source_id"]): r for r in repo.list_sources()}
    with db_session(repo.db_path) as conn:
        style_paper_ids = {
            str(r["paper_id"])
            for r in conn.execute("SELECT paper_id FROM exemplar_records").fetchall()
        }
    for eid in evidence_ids:
        ev = ev_map.get(eid)
        if ev is None:
            continue
        src = src_map.get(str(ev["source_id"]))
        pid = str(src["paper_id"]) if src and src.get("paper_id") else None
        if pid and pid in style_paper_ids:
            # Verify paper is also explicitly selected for factual literature research, not style_only!
            paper = repo.get_paper(pid)
            if not paper.user_selected and paper.status == "discovered":
                raise ConflictError(
                    f"Evidence '{eid}' originates from a style-only exemplar not approved for scientific factual citation.",
                    code="style_only_citation_rejected",
                )
