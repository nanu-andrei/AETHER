"""Unit tests for M3 structured PDF parsing, OCR fallback boundaries, overlap chunking, reranking, rebuild, and isolation."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from aether.domain.ids import new_uuid, sha256_bytes, utc_now
from aether.domain.schemas import ArtifactRecord
from aether.parsing.pipeline import parse_pdf_source
from aether.retrieval.chunker import chunk_original_text_source, chunk_parsed_document
from aether.retrieval.service import (
    LITERATURE_COLLECTION,
    ORIGINAL_COLLECTION,
    RetrievalService,
)
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import ensure_project_tree
from aether.storage.repositories import ProjectRepository


def _build_structured_pdf_bytes(title: str, body_blocks: list[str], *, include_blank_page: bool = False) -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    page1 = doc.new_page(width=612, height=792)
    text = f"{title}\n\n" + "\n\n".join(body_blocks)
    page1.insert_textbox(pymupdf.Rect(56, 56, 556, 736), text, fontsize=10.5)  # type: ignore[no-untyped-call]
    if include_blank_page:
        # Second page with tiny 1x1 image and zero embedded text -> scanned/suspect quality
        page2 = doc.new_page(width=612, height=792)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 2), False)
        pix.set_rect(pix.irect, (255, 255, 255))
        page2.insert_image(pymupdf.Rect(50, 50, 200, 200), pixmap=pix)
    out = bytes(doc.tobytes())  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return out


def test_structured_parsing_quality_gate_and_suspect_isolation(tmp_path: Path) -> None:
    pdf_bytes = _build_structured_pdf_bytes(
        "Section 1: Structured CSI Sensing Study",
        [
            "Figure 1: Spatial antenna layout across corridor checkpoints.",
            "Table 1: Validation Results\nMetric | Value | Unit\nF1 Score | 0.91 | ratio",
            "E_d = sum(abs(H_t - H_prev)) / N  (1)",
            "Section 2: References\nSmith et al., Wi-Fi Sensing Survey, 2023, https://doi.org/10.1000/ref-csi-2023",
        ],
        include_blank_page=True,
    )
    pdf_path = tmp_path / "structured.pdf"
    pdf_path.write_bytes(pdf_bytes)
    parsed = parse_pdf_source(
        pdf_path=pdf_path,
        source_id="src-struct-1",
        source_hash=sha256_bytes(pdf_bytes),
    )
    assert parsed.page_count == 2
    assert parsed.overall_quality == "suspect"
    assert 1 in parsed.suspect_page_indices
    assert parsed.requires_quality_approval is True
    assert parsed.structure is not None
    assert len(parsed.structure.figures) >= 1
    assert len(parsed.structure.equations) >= 1
    assert any(r.doi == "10.1000/ref-csi-2023" and r.year == 2023 for r in parsed.structure.references)

    chunks = chunk_parsed_document(
        parsed,
        source_type="literature",
        generation="gen-1",
        max_chars_per_chunk=220,
        overlap_chars=60,
    )
    assert any(c.eligible_for_evidence for c in chunks)
    assert any(c.flags.get("element_kind") == "equation" for c in chunks)


def test_project_and_collection_isolation_diversity_and_staged_rebuild(tmp_path: Path) -> None:
    proj_a = tmp_path / "proj_a"
    proj_b = tmp_path / "proj_b"
    tree_a = ensure_project_tree(proj_a)
    tree_b = ensure_project_tree(proj_b)
    repo_a = ProjectRepository(tree_a["database"] / "research.sqlite", project_id="proj-a")
    repo_b = ProjectRepository(tree_b["database"] / "research.sqlite", project_id="proj-b")
    repo_a.ensure_ready()
    repo_b.ensure_ready()

    # Register 2 papers in Project A (6 chunks on paper-1 to test diversity cap <= 3 per paper)
    long_p1 = " ".join(
        [f"Subcarrier coherence calibration batch {i} achieves 94 percent stability in 5.2 GHz corridor tests." for i in range(18)]
    )
    pdf_p1 = _build_structured_pdf_bytes("Section 1: Paper One Calibration", [long_p1])
    pdf_p2 = _build_structured_pdf_bytes(
        "Section 1: Paper Two Multipath",
        ["Alternative 5.2 GHz subcarrier coherence calibration improves dynamic door rejection in corridor tests."],
    )
    pdf_b = _build_structured_pdf_bytes(
        "Section 1: Secret Project B",
        ["Top secret quantum superconductor cohort B only."],
    )

    registered_papers: dict[str, str] = {}
    for repo, tree, paper_key, raw in (
        (repo_a, tree_a, "paper-1", pdf_p1),
        (repo_a, tree_a, "paper-2", pdf_p2),
        (repo_b, tree_b, "paper-b", pdf_b),
    ):
        paper_rec = repo.upsert_paper_candidate(
            normalized_doi=f"10.1000/{paper_key}",
            normalized_title=paper_key,
            display_title=paper_key,
            year=2024,
            authors=["Author Test"],
            venue="TestConf",
            publication_type="article",
            abstract=None,
            status="included",
            user_selected=True,
            provider_id="local_test",
        )
        registered_papers[paper_key] = paper_rec.paper_id
        sha, _ = put_blob_bytes(tree["sources/blobs"], raw)
        art = ArtifactRecord(
            artifact_id=new_uuid(),
            kind="acquired_pdf",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(raw),
            schema_version=1,
            producer_stage="STG-07",
            created_at=utc_now(),
        )
        repo.register_source_file(
            artifact=art,
            source_type="pdf",
            access_status="open_access",
            origin="https://example.org/p.pdf",
            license_name="cc-by",
            paper_id=paper_rec.paper_id,
        )

    svc_a = RetrievalService(project_root=proj_a, research_db_path=repo_a.db_path)
    svc_b = RetrievalService(project_root=proj_b, research_db_path=repo_b.db_path)

    reb1 = svc_a.rebuild_collection_index(collection_name=LITERATURE_COLLECTION, max_chars_per_chunk=220)
    reb2 = svc_a.rebuild_collection_index(collection_name=LITERATURE_COLLECTION, max_chars_per_chunk=220)
    svc_b.rebuild_collection_index(collection_name=LITERATURE_COLLECTION, max_chars_per_chunk=220)

    # First generation retired cleanly when second became active
    with db_session(repo_a.db_path) as conn:
        states = {
            str(r["generation_id"]): str(r["state"])
            for r in conn.execute("SELECT generation_id, state FROM index_generations").fetchall()
        }
    assert states[reb1.generation_id] == "retired"
    assert states[reb2.generation_id] == "active"

    # Project isolation check: Project A query NEVER leaks Project B's secret keyword
    res_a = svc_a.search(query="quantum superconductor cohort B", mode="hybrid_rerank", top_k=5)
    assert res_a.insufficient_evidence is True
    assert all("superconductor" not in h.text.lower() for h in res_a.hits)

    # Diversity cap limits paper-1 to max 3 chunks so paper-2 is also surfaced
    div_res = svc_a.search(query="5.2 GHz subcarrier coherence calibration corridor", mode="hybrid_rerank", top_k=6, max_per_paper=3)
    paper_1_hits = [h for h in div_res.hits if h.paper_id == registered_papers["paper-1"]]
    assert 1 <= len(paper_1_hits) <= 3
    assert any(h.paper_id == registered_papers["paper-2"] for h in div_res.hits)

    # Parent/adjacent context expansion returns siblings inside same generation & source
    ctx = svc_a.retrieve_context(div_res.hits[0].chunk_id, window=1)
    assert len(ctx) >= 1
    assert any(h.chunk_id == div_res.hits[0].chunk_id for h in ctx)

    # Original research collection stays strictly isolated from literature collection
    code_bytes = b"def compute_csi_variance(xs):\n    return sum(xs) / len(xs)\n"
    code_sha, _ = put_blob_bytes(tree_a["sources/blobs"], code_bytes)
    code_art = ArtifactRecord(
        artifact_id=new_uuid(),
        kind="original_code",
        relative_path=f"sources/blobs/{code_sha[:2]}/{code_sha}",
        sha256=code_sha,
        bytes=len(code_bytes),
        schema_version=1,
        producer_stage="STG-02",
        created_at=utc_now(),
    )
    code_src = repo_a.register_source_file(
        artifact=code_art,
        source_type="original_work",
        access_status="local_user_supplied",
        origin="original_work/detector.py",
        license_name=None,
        paper_id=None,
    )
    orig_chunks = chunk_original_text_source(
        source_id=str(code_src["source_id"]),
        source_hash=code_sha,
        relative_path="original_work/detector.py",
        text=code_bytes.decode("utf-8"),
        generation=new_uuid(),
    )
    svc_a.index_chunks(
        chunks=orig_chunks,
        collection_name=ORIGINAL_COLLECTION,
        config_hash=sha256_bytes(b"orig"),
        source_manifest_hash=sha256_bytes(b"orig"),
    )
    lit_hit = svc_a.search(query="compute_csi_variance", collection_name=LITERATURE_COLLECTION, source_type="literature")
    assert lit_hit.insufficient_evidence is True
    orig_hit = svc_a.search(query="compute_csi_variance", collection_name=ORIGINAL_COLLECTION, source_type="original_work")
    assert orig_hit.insufficient_evidence is False
    assert orig_hit.hits[0].element_kind == "original_code_or_summary"
