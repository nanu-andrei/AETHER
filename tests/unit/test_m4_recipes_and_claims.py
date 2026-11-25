"""Unit tests for M4 read-only AST ingestion, statistical/outlier/comparison recipes, and claim/contribution gates."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from aether.domain.errors import StaleApprovalError, ValidationError
from aether.domain.ids import new_uuid, utc_now
from aether.domain.schemas import ArtifactRecord, ClaimProposal, EvidenceCandidate
from aether.evidence.spans import validate_span
from aether.evidence.verification import (
    propose_contribution_statement,
    verify_and_stage_claim,
)
from aether.experiments.ingestion import scan_research_inventory
from aether.experiments.runner import run_whitelisted_recipe
from aether.parsing.pipeline import parse_pdf_source
from aether.retrieval.chunker import chunk_parsed_document
from aether.retrieval.service import LITERATURE_COLLECTION, RetrievalService
from aether.services.sample_fixture import generate_sample_fixture_bundle
from aether.storage.blobs import put_blob_bytes
from aether.storage.paths import ensure_project_tree
from aether.storage.repositories import ProjectRepository


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def test_readonly_ast_ingestion_pii_detection_and_deterministic_recipes(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    tree = ensure_project_tree(proj)
    repo = ProjectRepository(tree["database"] / "research.sqlite", project_id="p-m4")
    repo.ensure_ready()

    # Dangerous Python module that MUST NEVER be executed/imported during scan
    evil_py = proj / "original_work" / "dangerous_experiment.py"
    evil_py.write_text(
        "raise RuntimeError('MUST NEVER BE EXECUTED')\n\nclass Detector:\n    pass\n\ndef run_trial(x):\n    return x\n",
        encoding="utf-8",
    )

    csv_path = proj / "original_work" / "measurements.csv"
    _write_csv(
        csv_path,
        ["session_id", "condition", "score", "patient_email"],
        [
            ["s1", "empty", 0.10, "a@example.org"],
            ["s2", "empty", 0.12, "b@example.org"],
            ["s3", "empty", 0.14, "c@example.org"],
            ["s4", "empty", 0.11, "d@example.org"],
            ["s1", "occupied", 0.80, "a@example.org"],  # intentional session leakage across conditions!
            ["s5", "occupied", 0.82, "e@example.org"],
            ["s6", "occupied", 0.84, "f@example.org"],
            ["s7", "occupied", 9.90, "g@example.org"],  # intentional extreme outlier
        ],
    )

    inv = scan_research_inventory(project_id="p-m4", project_root=proj, repo=repo)
    assert len(inv.code_files) == 1
    assert "run_trial" in inv.code_files[0].functions
    assert "Detector" in inv.code_files[0].classes
    assert any("patient_email" in f for f in inv.sensitivity_flags)

    # 1. Descriptive stats
    desc = run_whitelisted_recipe(
        recipe_id="descriptive_stats_v1",
        project_root=proj,
        relative_csv_path="original_work/measurements.csv",
        params_dict={"value_col": "score", "units": "csi_units"},
    )
    m_desc = {m["metric"]: m["value"] for m in desc.metrics}
    assert desc.raw_output["n"] == 8
    assert m_desc["median"] == pytest.approx(0.47, abs=1e-3)

    # 2. Outlier IQR detection catches row index 7 (9.90)
    out = run_whitelisted_recipe(
        recipe_id="outlier_iqr_v1",
        project_root=proj,
        relative_csv_path="original_work/measurements.csv",
        params_dict={"value_col": "score", "iqr_multiplier": 1.5, "units": "csi_units"},
    )
    assert out.raw_output["outlier_count"] == 1
    assert 7 in out.raw_output["outlier_indices"]  # type: ignore[operator]

    # 3. Group comparison catches session_id='s1' leakage between 'empty' and 'occupied'
    cmp_res = run_whitelisted_recipe(
        recipe_id="compare_groups_v1",
        project_root=proj,
        relative_csv_path="original_work/measurements.csv",
        params_dict={"group_col": "condition", "value_col": "score", "session_col": "session_id", "units": "csi_units"},
    )
    assert cmp_res.raw_output["session_leakage_detected"] is True
    assert float(cmp_res.raw_output["mean_difference"]) > 0.0  # type: ignore[arg-type]

    # 4. Unsupported recipe strictly rejected
    with pytest.raises(ValidationError, match="Unsupported"):
        run_whitelisted_recipe(
            recipe_id="exec_arbitrary_script",
            project_root=proj,
            relative_csv_path="original_work/measurements.csv",
        )


def test_claim_contradiction_detection_retraction_and_contribution_gate(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    tree = ensure_project_tree(proj)
    repo = ProjectRepository(tree["database"] / "research.sqlite", project_id="p-claims")
    repo.ensure_ready()

    bundle = generate_sample_fixture_bundle()
    sha, _ = put_blob_bytes(tree["sources/blobs"], bundle.pdf_bytes)
    paper = repo.upsert_paper_candidate(
        normalized_doi="10.1000/sample-csi",
        normalized_title="sample csi",
        display_title="Sample CSI Study",
        year=2024,
        authors=["Test Author"],
        venue="TestVenue",
        publication_type="article",
        abstract=None,
        status="acquired",
        user_selected=True,
        provider_id="local_test",
    )
    art = ArtifactRecord(
        artifact_id=new_uuid(),
        kind="acquired_pdf",
        relative_path=f"sources/blobs/{sha[:2]}/{sha}",
        sha256=sha,
        bytes=len(bundle.pdf_bytes),
        schema_version=1,
        producer_stage="STG-07",
        created_at=utc_now(),
    )
    src = repo.register_source_file(
        artifact=art,
        source_type="literature",
        access_status="open_access",
        origin="local://sample",
        license_name="CC0",
        paper_id=paper.paper_id,
    )
    parsed = parse_pdf_source(
        pdf_path=tree["sources/blobs"] / sha[:2] / sha,
        source_id=str(src["source_id"]),
        source_hash=sha,
    )
    gen_id = new_uuid()
    chunks = chunk_parsed_document(parsed, source_type="literature", generation=gen_id, paper_id=paper.paper_id)
    RetrievalService(project_root=proj, research_db_path=repo.db_path).index_chunks(
        chunks=chunks,
        collection_name=LITERATURE_COLLECTION,
        config_hash=sha,
        source_manifest_hash=sha,
    )
    block_map = {b.block_id: b for b in parsed.blocks}
    sup_chunk = next(c for c in chunks if "normalized subcarrier variance" in c.text)
    con_chunk = next(c for c in chunks if "metallic door motion" in c.text)
    s_pos = sup_chunk.text.find("normalized subcarrier variance")
    c_pos = con_chunk.text.find("metallic door motion")

    ev_sup = validate_span(
        candidate=EvidenceCandidate(chunk_id=sup_chunk.chunk_id, start=s_pos, end=s_pos + 28, relation="supports", rationale="static"),
        chunk=sup_chunk,
        block=block_map[sup_chunk.block_id],
    )
    ev_con = validate_span(
        candidate=EvidenceCandidate(chunk_id=con_chunk.chunk_id, start=c_pos, end=c_pos + 20, relation="contradicts", rationale="door"),
        chunk=con_chunk,
        block=block_map[con_chunk.block_id],
    )
    repo.record_evidence_batch([ev_sup, ev_con])

    # Literature claim ignoring contradicting evidence is flagged 'contradicted'
    c_unaddressed = verify_and_stage_claim(
        repo=repo,
        proposal=ClaimProposal(
            text="Subcarrier variance separates static presence reliably.",
            kind="literature",
            evidence_ids=(ev_sup.evidence_id,),
        ),
    )
    assert c_unaddressed.verification_state == "contradicted"
    assert ev_con.evidence_id in c_unaddressed.contradicting_evidence_ids

    # Claim acknowledging BOTH supporting + contradicting evidence passes as 'verified'
    c_balanced = verify_and_stage_claim(
        repo=repo,
        proposal=ClaimProposal(
            text="Subcarrier variance separates static presence unless metallic door motion causes transients.",
            kind="literature",
            evidence_ids=(ev_sup.evidence_id, ev_con.evidence_id),
        ),
    )
    assert c_balanced.verification_state == "verified"

    # Overclaim superlative rejected
    c_hype = verify_and_stage_claim(
        repo=repo,
        proposal=ClaimProposal(
            text="This method achieves universal superiority as the first ever solution.",
            kind="literature",
            evidence_ids=(ev_sup.evidence_id, ev_con.evidence_id),
        ),
    )
    assert c_hype.verification_state == "rejected"

    # Contribution gate enforces wording + limitations + exact-hash approval
    with pytest.raises(ValidationError, match="prohibited"):
        propose_contribution_statement(
            repo=repo,
            statement="World's first state of the art presence detector.",
            kind="method",
            evidence_ids=[ev_sup.evidence_id],
            result_ids=[],
            limitations=["Limited to 120 traces."],
        )

    rid = new_uuid()
    run = repo.create_run(run_id=rid, thread_id=rid, config_hash=sha, workflow_version="0.1.0")
    contrib = propose_contribution_statement(
        repo=repo,
        statement="Empirical evaluation of normalized variance with corridor door caveats.",
        kind="evaluation",
        evidence_ids=[ev_sup.evidence_id, ev_con.evidence_id],
        result_ids=[],
        limitations=["Requires session calibration before deployment."],
        run_id=str(run["run_id"]),
    )
    assert contrib.status == "proposed"
    assert contrib.approval_id is not None

    with pytest.raises(StaleApprovalError):
        repo.decide_contribution(
            contribution_id=contrib.contribution_id,
            decision="approved",
            expected_target_hash="0" * 64,
        )
    decided = repo.decide_contribution(
        contribution_id=contrib.contribution_id,
        decision="approved",
        expected_target_hash=contrib.target_hash,
    )
    assert decided["status"] == "approved"
