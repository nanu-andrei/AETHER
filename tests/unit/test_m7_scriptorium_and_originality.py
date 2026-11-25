"""Unit tests for M7 AETHER Scriptorium: ICORE rankings, rights/staleness, two-lane RAG, originality & rubric."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from aether.config.settings import Settings
from aether.domain.errors import ConflictError, StaleApprovalError, ValidationError
from aether.domain.ids import new_uuid, utc_now
from aether.domain.schemas import ArtifactRecord, EvidenceRecord, Locator
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import save_section_document
from aether.manuscript.export import export_manuscript_bundle
from aether.manuscript.schema import (
    CitationRun,
    Heading,
    LimitationBlock,
    Paragraph,
    SectionDocument,
    TextRun,
)
from aether.services.projects import ProjectService
from aether.services.retrieval import RetrievalAppService
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository
from aether.writing_style.originality import run_originality_check
from aether.writing_style.profiles import (
    build_style_patterns_and_profile,
    decide_style_profile_approval,
)
from aether.writing_style.ranking import Rank, load_ranking_snapshot, verify_venue_rank
from aether.writing_style.retrieval import search_style_patterns
from aether.writing_style.review import run_style_review
from aether.writing_style.selection import (
    invalidate_paper_exemplars_and_profiles,
    register_and_verify_exemplar,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_pdf_bytes(paragraphs: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 56
    for para in paragraphs:
        page.insert_textbox(pymupdf.Rect(56, y, 556, y + 120), para, fontsize=10)
        y += 125
    data = doc.tobytes()
    doc.close()
    return data


def _add_local_paper_with_pdf(
    *,
    project_root: Path,
    repo: ProjectRepository,
    title: str,
    venue: str,
    year: int,
    doi: str,
    paragraphs: list[str],
    user_selected: bool = False,
    status: str = "discovered",
) -> tuple[str, str]:
    paper = repo.upsert_paper_candidate(
        normalized_doi=doi,
        normalized_title=title.lower(),
        display_title=title,
        year=year,
        authors=["Alice Researcher", "Bob Systems"],
        venue=venue,
        publication_type="journal-article",
        abstract=paragraphs[0],
        status=status,
        user_selected=user_selected,
        retraction_status="none",
        provider_id="crossref",
    )
    pdf_bytes = _make_pdf_bytes(paragraphs)
    sha, _ = put_blob_bytes(project_root / "sources" / "blobs", pdf_bytes)
    src = repo.register_source_file(
        artifact=ArtifactRecord(
            artifact_id=new_uuid(),
            kind="pdf_source",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(pdf_bytes),
            schema_version=1,
            producer_stage="STG-05",
            created_at=utc_now(),
        ),
        source_type="pdf",
        access_status="open_access",
        origin=f"https://example.org/{doi}.pdf",
        license_name="CC-BY-4.0",
        paper_id=paper.paper_id,
    )
    return paper.paper_id, str(src["source_id"])


def test_icore_venue_ranking_workshop_exclusion_and_rights_gate(tmp_path: Path) -> None:
    snap = load_ranking_snapshot(REPO_ROOT, "ICORE2026")
    entry, rank, track_ok, _ = verify_venue_rank(snap, venue_name="MobiCom")
    assert entry is not None and rank == Rank.A_STAR and track_ok is True

    _, r_mobisys, ok_m, _ = verify_venue_rank(snap, venue_name="MobiSys")
    assert r_mobisys == Rank.A and ok_m is True

    _, r_wisec, ok_w, _ = verify_venue_rank(snap, venue_name="WiSec")
    assert r_wisec == Rank.B and ok_w is True

    # Workshop co-located with MobiCom, posters, C-tier, and unknown venues must be rejected
    _, r_ws, ok_ws, _ = verify_venue_rank(snap, venue_name="MobiCom Workshop on Wireless AI")
    assert r_ws == Rank.UNKNOWN and ok_ws is False

    _, r_post, ok_post, _ = verify_venue_rank(snap, venue_name="MobiCom", publication_type="poster")
    assert r_post == Rank.UNKNOWN and ok_post is False

    _, r_c, _, _ = verify_venue_rank(snap, venue_name="LocalConfC")
    assert r_c == Rank.OTHER


def test_calibration_threshold_invalidation_two_lane_isolation_and_originality(tmp_path: Path) -> None:
    settings = Settings(data_root=tmp_path / "projects")
    proj_svc = ProjectService(settings, repo_root=tmp_path)
    proj = proj_svc.create_project(slug="m7-unit", display_name="M7 Scriptorium", objective="Test style craft")
    project_root = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=proj.project_id)
    repo.ensure_ready()

    # Register 5 eligible A*/A exemplars + 1 blocked rights exemplar + 1 factual selected source
    exemplar_venues = [
        ("MobiCom", 2024, "10.1145/ex1"),
        ("MobiSys", 2023, "10.1145/ex2"),
        ("SenSys", 2024, "10.1145/ex3"),
        ("NSDI", 2022, "10.5555/ex4"),
        ("PerCom", 2024, "10.1109/ex5"),
    ]
    sample_paras = [
        "Introduction\nExisting indoor wireless monitors often fail when multipath clutter shifts across room boundaries because naive thresholds cannot separate noise.",
        "Methodology\nWe propose a calibrated variance pipeline step by step using bounded subcarrier sanitization across balanced hardware captures.",
        "Results\nUnder residential line-of-sight conditions, median precision achieved 91.5% across 40 ms latency intervals with explicit calibration bounds.",
        "Limitations\nFailure cases occur when unmodeled corridor reflectors dominate; these findings cannot establish universal building transfer without recalibration.",
    ]
    ex_paper_ids: list[str] = []
    for idx, (ven, yr, doi) in enumerate(exemplar_venues):
        pid, _sid = _add_local_paper_with_pdf(
            project_root=project_root,
            repo=repo,
            title=f"Ranked Full Research Paper {idx + 1}",
            venue=ven,
            year=yr,
            doi=doi,
            paragraphs=[p + f" Distinct exemplar marker {idx}." for p in sample_paras],
        )
        ex_paper_ids.append(pid)
        rec = register_and_verify_exemplar(
            repo_root=REPO_ROOT,
            project_root=project_root,
            repo=repo,
            paper_id=pid,
            venue_name=ven,
            publication_year=yr,
        )
        assert rec["eligibility_status"] == "eligible"

    # Build profile with 1 vs 5 exemplars -> calibrated cleanly with 5 (3+ A/A*)
    prof = build_style_patterns_and_profile(project_root=project_root, repo=repo)
    assert prof["calibration_state"] == "calibrated"
    assert prof["eligible_exemplar_count"] == 5

    # Approve style profile via exact hash (wrong hash raises StaleApprovalError)
    with pytest.raises(StaleApprovalError):
        decide_style_profile_approval(
            repo=repo,
            profile_version_id=str(prof["profile_version_id"]),
            decision="approved",
            expected_profile_hash="0" * 64,
        )
    app = decide_style_profile_approval(
        repo=repo,
        profile_version_id=str(prof["profile_version_id"]),
        decision="approved",
        expected_profile_hash=str(prof["profile_hash"]),
    )
    assert app.status == "approved"

    # Separated Style RAG returns abstracted cards only (zero raw exemplar verbatim text)
    cards = search_style_patterns(repo, section_role="results", limit=5)
    assert len(cards) >= 1
    assert "Failure cases occur when unmodeled corridor reflectors" not in json.dumps(cards)

    # Blocked rights paper stays 'blocked' and excluded
    blk_pid, _ = _add_local_paper_with_pdf(
        project_root=project_root,
        repo=repo,
        title="Closed Rights Paper",
        venue="MobiCom",
        year=2024,
        doi="10.1145/closed",
        paragraphs=sample_paras,
    )
    blk_rec = register_and_verify_exemplar(
        repo_root=REPO_ROOT,
        project_root=project_root,
        repo=repo,
        paper_id=blk_pid,
        venue_name="MobiCom",
        local_processing_allowed=False,
    )
    assert blk_rec["eligibility_status"] == "blocked"

    # Style-only exemplar evidence cannot be cited as scientific literature evidence without factual selection
    RetrievalAppService(settings, repo_root=tmp_path).rebuild_index("m7-unit")
    with db_session(repo.db_path) as conn:
        ch = conn.execute("SELECT chunk_id, source_id, source_hash, text FROM chunks LIMIT 1").fetchone()
    assert ch is not None
    style_ev = new_uuid()
    repo.record_evidence_batch(
        [
            EvidenceRecord(
                evidence_id=style_ev,
                chunk_id=str(ch["chunk_id"]),
                locator=Locator(
                    source_id=str(ch["source_id"]),
                    source_hash=str(ch["source_hash"]),
                    page_index=0,
                    block_id="blk-s",
                    start=0,
                    end=20,
                ),
                exact_text=str(ch["text"])[:20],
                relation="supports",
                status="span_verified",
            )
        ]
    )
    with pytest.raises(ConflictError) as style_err:
        save_section_document(
            project_root=project_root,
            repo=repo,
            doc=SectionDocument(
                section_id="introduction",
                section_kind="introduction",
                title="Introduction",
                blocks=[
                    Heading(block_id="h1", level=1, text="Intro"),
                    Paragraph(block_id="p1", runs=[CitationRun(evidence_ids=[style_ev])]),
                ],
            ),
            check_concurrency=False,
        )
    assert style_err.value.code == "style_only_citation_rejected"

    # Originality check flags verbatim >= 12-word sequence copied from source PDF and blocks verified export!
    copied_doc = SectionDocument(
        section_id="results",
        section_kind="results",
        title="Results",
        is_synthetic=True,
        blocks=[
            Heading(block_id="h1", level=1, text="Results"),
            Paragraph(
                block_id="p1",
                runs=[
                    TextRun(
                        text="Existing indoor wireless monitors often fail when multipath clutter shifts across room boundaries because naive thresholds cannot separate noise."
                    )
                ],
            ),
            LimitationBlock(block_id="l1", text="Scoped to synthetic evaluation."),
        ],
    )
    save_section_document(project_root=project_root, repo=repo, doc=copied_doc, check_concurrency=False)
    orig_bad = run_originality_check(project_root=project_root, repo=repo)
    assert orig_bad["status"] == "flagged_needs_review"
    assert len(orig_bad["matches"]) >= 1

    # Approve manuscript hash anyway -> verified export MUST STILL block on flagged originality!
    run_id = repo.ensure_manuscript_run()
    m_hash = repo.compute_current_manuscript_hash()
    pending_fm = repo.create_or_get_pending_approval(run_id=run_id, kind=ApprovalKind.FINAL_MANUSCRIPT, target_hash=m_hash)
    repo.decide_approval(run_id=run_id, approval_id=pending_fm.approval_id, decision="approved", expected_target_hash=m_hash)
    with pytest.raises(ValidationError) as orig_block:
        export_manuscript_bundle(project_root=project_root, repo=repo, title="Copy Blocked", mode="verified", compile_pdf=False)
    assert orig_block.value.code == "originality_flagged_blocks_export"

    # Original rewrite passes originality & publication rubric cleanly
    original_doc = SectionDocument(
        section_id="results",
        section_kind="results",
        title="Results",
        is_synthetic=True,
        blocks=[
            Heading(block_id="h1", level=1, text="Results"),
            Paragraph(
                block_id="p1",
                runs=[TextRun(text="Measured subcarrier dispersion remained bounded within the local testbed cohort across all evaluated runs.")],
            ),
            LimitationBlock(block_id="l1", text="Observations apply strictly to the local calibration recordings."),
        ],
    )
    save_section_document(project_root=project_root, repo=repo, doc=original_doc, check_concurrency=False)
    meth_doc = SectionDocument(
        section_id="methodology",
        section_kind="methodology",
        title="Methodology",
        is_synthetic=True,
        blocks=[
            Heading(block_id="mh1", level=1, text="Methodology"),
            Paragraph(block_id="mp1", runs=[TextRun(text="Deterministic data pipelines quantify dispersion reproducibly.")]),
        ],
    )
    save_section_document(project_root=project_root, repo=repo, doc=meth_doc, check_concurrency=False)

    orig_clear = run_originality_check(project_root=project_root, repo=repo)
    assert orig_clear["status"] == "clear"
    rubric = run_style_review(project_root=project_root, repo=repo)
    assert rubric["hard_failure"] is False
    assert rubric["rubric_total_score"] >= 85.0

    # Retracting an exemplar invalidates approved WritingProfile to 'stale'
    inv = invalidate_paper_exemplars_and_profiles(repo, paper_id=ex_paper_ids[0], reason="Publisher retraction notice")
    assert inv["invalidated_exemplars"] == 1
    assert inv["invalidated_profiles"] >= 1
