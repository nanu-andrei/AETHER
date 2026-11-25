"""Unit tests for M5 manuscript AST locking, LaTeX/BibTeX safety, Matplotlib figures, and export hardening."""

from __future__ import annotations

from pathlib import Path

import pytest

from aether.config.settings import Settings
from aether.domain.errors import (
    ConflictError,
    SecurityBoundaryError,
    StaleApprovalError,
    ValidationError,
)
from aether.domain.ids import new_uuid, sha256_bytes, utc_now
from aether.domain.schemas import ArtifactRecord, EvidenceRecord, Locator
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import save_section_document
from aether.manuscript.bibtex import build_verified_bibtex
from aether.manuscript.export import _safe_arcname, export_manuscript_bundle
from aether.manuscript.figures import generate_metrics_figure
from aether.manuscript.latex import compile_tex_sandboxed, latex_text, render_manuscript_latex
from aether.manuscript.schema import (
    CitationRun,
    FigureRefBlock,
    Heading,
    LimitationBlock,
    Paragraph,
    ResultRun,
    SectionDocument,
    TextRun,
)
from aether.services.experiments import ExperimentAppService
from aether.services.projects import ProjectService
from aether.services.retrieval import RetrievalAppService
from aether.services.runs import RunService
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository


def _setup_project_with_result_and_evidence(tmp_path: Path) -> tuple[Path, ProjectRepository, str, str, str]:
    settings = Settings(data_root=tmp_path / "projects")
    proj_svc = ProjectService(settings, repo_root=tmp_path)
    proj = proj_svc.create_project(
        slug="m5-unit",
        display_name="M5 Unit Project",
        objective="Test M5 authoring and export invariants",
    )
    sample = RunService(settings, repo_root=tmp_path).setup_sample_workspace("m5-unit")
    project_root = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=proj.project_id)
    repo.ensure_ready()

    pdf_bytes = (project_root / sample.pdf_relative_path).read_bytes()
    pdf_sha, _ = put_blob_bytes(project_root / "sources" / "blobs", pdf_bytes)
    art = ArtifactRecord(
        artifact_id=new_uuid(),
        kind="pdf_source",
        relative_path=f"sources/blobs/{pdf_sha[:2]}/{pdf_sha}",
        sha256=pdf_sha,
        bytes=len(pdf_bytes),
        schema_version=1,
        producer_stage="STG-05",
        created_at=utc_now(),
    )
    repo.register_source_file(
        artifact=art,
        source_type="pdf",
        access_status="user_supplied",
        origin="synthetic:sample_paper.pdf",
        license_name="synthetic-sample",
    )
    RetrievalAppService(settings, repo_root=tmp_path).rebuild_index("m5-unit")
    exp_res = ExperimentAppService(settings, repo_root=tmp_path).run_recipe(
        "m5-unit",
        recipe_id="descriptive_stats_v1",
        relative_csv_path="original_work/synthetic_occupancy_sessions.csv",
        params={"value_col": "csi_variance_score", "units": "score"},
    )
    with db_session(repo.db_path) as conn:
        row = conn.execute(
            "SELECT chunk_id, source_id, source_hash, text FROM chunks ORDER BY rowid ASC LIMIT 1"
        ).fetchone()
    assert row is not None
    chunk_id = str(row["chunk_id"])
    ev_id = new_uuid()
    repo.record_evidence_batch(
        [
            EvidenceRecord(
                evidence_id=ev_id,
                chunk_id=chunk_id,
                locator=Locator(
                    source_id=str(row["source_id"]),
                    source_hash=str(row["source_hash"]),
                    page_index=0,
                    block_id="blk-1",
                    start=0,
                    end=min(40, len(str(row["text"]))),
                ),
                exact_text=str(row["text"])[:40],
                relation="supports",
                status="span_verified",
            )
        ]
    )
    return project_root, repo, exp_res.result_ids[0], ev_id, chunk_id


def test_latex_escaping_rejects_raw_primitives() -> None:
    escaped = latex_text("100% sensitivity & $50_metric #1 ~ ^ {}")
    assert r"\%" in escaped
    assert r"\&" in escaped
    assert r"\$" in escaped
    assert r"\_" in escaped
    for bad in (r"\write18{calc}", r"\input{/etc/passwd}", r"\include{foo}", r"\openout1=bad"):
        with pytest.raises(SecurityBoundaryError):
            latex_text(bad)


def test_optimistic_concurrency_and_stale_approval_invalidation(tmp_path: Path) -> None:
    project_root, repo, result_id, ev_id, _chunk = _setup_project_with_result_and_evidence(tmp_path)
    doc1 = SectionDocument(
        section_id="results",
        section_kind="results",
        title="Experimental Results",
        is_synthetic=True,
        blocks=[
            Heading(block_id="h1", level=1, text="Results"),
            Paragraph(
                block_id="p1",
                runs=[
                    TextRun(text="Mean score "),
                    ResultRun(result_id=result_id, format="decimal_2"),
                    TextRun(text=" aligned with "),
                    CitationRun(evidence_ids=[ev_id]),
                ],
            ),
            LimitationBlock(block_id="lim1", text="Scoped to synthetic cohort."),
        ],
    )
    rev1 = save_section_document(
        project_root=project_root,
        repo=repo,
        doc=doc1,
        expected_revision_id=None,
        check_concurrency=True,
    )

    with pytest.raises(ConflictError) as conflict:
        save_section_document(
            project_root=project_root,
            repo=repo,
            doc=doc1,
            expected_revision_id="00000000-0000-0000-0000-000000000000",
            check_concurrency=True,
        )
    assert conflict.value.code == "revision_conflict"

    run_id = repo.ensure_manuscript_run()
    m_hash = repo.compute_current_manuscript_hash()
    pending = repo.create_or_get_pending_approval(
        run_id=run_id,
        kind=ApprovalKind.FINAL_MANUSCRIPT,
        target_hash=m_hash,
    )
    repo.decide_approval(
        run_id=run_id,
        approval_id=pending.approval_id,
        decision="approved",
        expected_target_hash=m_hash,
    )

    doc2 = doc1.model_copy(update={"title": "Updated Experimental Results"})
    save_section_document(
        project_root=project_root,
        repo=repo,
        doc=doc2,
        expected_revision_id=rev1["revision_id"],
        check_concurrency=True,
    )
    latest_app = repo.get_approval(pending.approval_id)
    assert latest_app.status == "stale"

    with pytest.raises(StaleApprovalError):
        export_manuscript_bundle(
            project_root=project_root,
            repo=repo,
            title="Stale Check Paper",
            mode="verified",
            compile_pdf=False,
        )


def test_bibtex_blocks_unverified_and_retracted_citations(tmp_path: Path) -> None:
    _project_root, repo, _res_id, ev_id, chunk_id = _setup_project_with_result_and_evidence(tmp_path)
    ev_map, entries, bib = build_verified_bibtex(repo, cited_evidence_ids={ev_id})
    assert ev_id in ev_map
    assert len(entries) == 1
    assert "@article{" in bib

    with pytest.raises(ValidationError):
        build_verified_bibtex(repo, cited_evidence_ids={"missing-evidence-id"})

    p_row = repo.upsert_paper_candidate(
        normalized_doi="10.1000/retracted-test",
        normalized_title="retracted study on occupancy",
        display_title="Retracted Study On Occupancy",
        year=2022,
        authors=["J. Doe"],
        venue="Retracted Venue",
        publication_type="journal-article",
        abstract=None,
        status="retracted_excluded",
        user_selected=False,
        retraction_status="retracted",
        provider_id="crossref",
    )
    sha_dummy = "a" * 64
    ret_art = ArtifactRecord(
        artifact_id=new_uuid(),
        kind="pdf_source",
        relative_path="sources/blobs/aa/" + sha_dummy,
        sha256=sha_dummy,
        bytes=10,
        schema_version=1,
        producer_stage="STG-05",
        created_at=utc_now(),
    )
    src_row = repo.register_source_file(
        artifact=ret_art,
        source_type="pdf",
        access_status="open_access",
        origin="https://example.org/retracted.pdf",
        license_name="unknown",
        paper_id=p_row.paper_id,
    )
    src_id = str(src_row["source_id"])
    ret_ev = new_uuid()
    repo.record_evidence_batch(
        [
            EvidenceRecord(
                evidence_id=ret_ev,
                chunk_id=chunk_id,
                locator=Locator(
                    source_id=src_id,
                    source_hash=sha_dummy,
                    page_index=0,
                    block_id="blk-ret",
                    start=0,
                    end=20,
                ),
                exact_text="Retracted claim span",
                relation="supports",
                status="span_verified",
            )
        ]
    )
    with pytest.raises(ValidationError) as exc_info:
        build_verified_bibtex(repo, cited_evidence_ids={ret_ev})
    assert exc_info.value.code == "retracted_citation_blocked"


def test_matplotlib_figure_generation_and_compiler_absence_honesty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_root, repo, result_id, ev_id, _chunk = _setup_project_with_result_and_evidence(tmp_path)
    fig = generate_metrics_figure(project_root=project_root, repo=repo)
    assert fig.is_synthetic is True
    assert "[Synthetic Fixture]" in fig.title
    assert result_id in fig.result_ids

    with pytest.raises(ValidationError):
        generate_metrics_figure(project_root=project_root, repo=repo, result_ids=["no-such-result"])

    monkeypatch.setattr("aether.manuscript.latex.detect_tex_compiler", lambda: None)
    work = tmp_path / "texwork"
    work.mkdir()
    (work / "paper.tex").write_text(r"\documentclass{article}\begin{document}Hi\end{document}", encoding="utf-8")
    status_str, pdf_path, detail = compile_tex_sandboxed(workdir=work)
    assert status_str == "compiler_unavailable"
    assert pdf_path is None
    assert "No local TeX compiler" in detail

    for unsafe in ("../evil.txt", r"..\..\bad", "C:\\windows\\system32\\cmd.exe"):
        with pytest.raises(ValidationError):
            _safe_arcname(unsafe)

    doc = SectionDocument(
        section_id="results",
        section_kind="results",
        title="Results",
        is_synthetic=True,
        blocks=[
            Paragraph(
                block_id="p1",
                runs=[ResultRun(result_id=result_id, format="decimal_2"), CitationRun(evidence_ids=[ev_id])],
            ),
            FigureRefBlock(
                block_id="f1",
                artifact_id=fig.png_artifact_id,
                label="Figure 1",
                caption="Metrics",
                is_synthetic=True,
            ),
        ],
    )
    ev_map, _entries, _bib = build_verified_bibtex(repo, cited_evidence_ids={ev_id})
    tex = render_manuscript_latex(
        title="Test",
        sections=[doc],
        evidence_citations=ev_map,
        result_values={result_id: 0.5},
        figure_filenames={fig.png_artifact_id: "figure_1.png"},
        draft_watermark=True,
    )
    assert r"\includegraphics" in tex
    assert "DRAFT EXPORT" in tex
    assert sha256_bytes(tex.encode("utf-8"))
