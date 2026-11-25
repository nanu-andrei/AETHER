"""Integration tests for M3 36-question gold RAG benchmark, CLI command, and retrieval API routes."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config.settings import Settings
from aether.domain.ids import new_uuid, utc_now
from aether.domain.schemas import ArtifactRecord
from aether.retrieval.benchmark import evaluate_retrieval_benchmark, load_gold_questions
from aether.retrieval.service import LITERATURE_COLLECTION, RetrievalService
from aether.services.projects import ProjectService
from aether.storage.blobs import put_blob_bytes
from aether.storage.repositories import ProjectRepository


def _corpus_papers() -> list[tuple[str, list[str]]]:
    return [
        (
            "Paper A: Calibration and Multipath Limits",
            [
                "Section 1: Methods\nControlled residential CSI measurements across 120 balanced sessions showed normalized subcarrier variance separates RF drift.",
                "In our calibration cohort at 5.2 GHz, threshold calibration achieved precision above 0.90 under line-of-sight geometry.",
                "Section 2: Limitations\nTransient metallic door motion and AP roaming caused false-positive occupancy spikes in 14 percent of corridor traces.",
                "Therefore stationary presence detection requires explicit session-level calibration rather than a universal threshold.",
                "Section 3: Equations\nE_d = sum(abs(H_t - H_prev)) / N  (1)\nDoppler energy score E_d quantifies amplitude variance over the sliding time window.",
                "Table 1: Residential Validation Summary\nMetric | Value | Unit\nF1 | 0.91 | ratio\nRMSE | 0.042 | ratio\nLatency | 18 ms | time",
            ],
        ),
        (
            "Paper B: Hardware Platforms and Interference",
            [
                "Section 1: Physical Layer\nOFDM 802.11ax channel matrix conditioning applies linear CSI phase sanitization across MIMO antennas.",
                "Intel 5300 NIC captures 3x3 MIMO across 30 subcarriers at a sampling rate of 200 Hz, whereas ESP32-S3 microcontroller CSI extraction balances baud throughput.",
                "Open-source Nexmon CSI firmware runs on Broadcom BCM43455c0 inside Raspberry Pi 4 for reproducible captures.",
                "Section 2: Interference\nCo-located microwave oven operation at 2.4 GHz causes spectral interference and burst packet loss.",
                "Median filter over a sliding window of 15 samples suppresses transient outlier spikes cleanly.",
                "Coarse RSSI received signal strength drops 22 percent in sensitivity under indoor multipath fading compared to CSI phase diversity.",
            ],
        ),
        (
            "Paper C: Clinical, Generalization, and Ablations",
            [
                "Section 1: Applications\nDevice-free passive sensing preserves non-imaging privacy compared with RGB cameras in assisted living.",
                "Thoracic chest displacement reveals resting breathing frequency near 0.25 Hz for a stationary occupant.",
                "Elderly fall detection in post-acute care provides a privacy-preserving alternative compared to millimeter wave radar.",
                "Section 2: Cross-Environment Benchmarks\nCross-environment domain shift in a concrete reinforcement hospital ward causes noticeable accuracy degradation.",
                "On the WiAR cross-room human activity benchmark covering 16 gesture classes from 10 volunteers, PCA eigenvector 2 denoising and DBSCAN clutter suppression help generalization.",
                "95 percent confidence interval AUC reached 0.94 with mean detection latency 45 ms.",
                "Ablation: amplitude-only versus complex conjugate phase correlation shows an ablation gap of 0.08 F1.",
            ],
        ),
        (
            "Paper D: Corridor Contrasts, Calibration Drift & Security",
            [
                "Section 1: Corridor & Living Room Edge Cases\nTable 2: Hallway Corridor Multipath\nCondition | Error Rate | SNR\nCorridor | 0.12 | 19.5 dB",
                "Pet dogs under 8 kg trigger residential false alarms during empty room baseline checks.",
                "Humidity condensation and HVAC fan oscillation induce slow phase drift false positives.",
                "Seasonal furniture rearrangement requires a baseline recalibration interval every 7 days.",
                "Section 2: Synchronization & Defense\nCarrier frequency offset CFO and sampling frequency offset SFO are removed via linear phase fit; half-wavelength antenna spacing boosts spatial diversity.",
                "Duty cycle wake-up radio achieves a power budget of 38 milliwatts extending battery lifetime; packet authentication resists adversarial ambient backscatter spoofing injection.",
            ],
        ),
    ]


def _make_pdf(title: str, paragraphs: list[str]) -> bytes:
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    for i in range(0, len(paragraphs), 3):
        page = doc.new_page(width=612, height=792)
        chunk_txt = (f"{title}\n\n" if i == 0 else "") + "\n\n".join(paragraphs[i : i + 3])
        page.insert_textbox(pymupdf.Rect(56, 56, 556, 736), chunk_txt, fontsize=10.5)  # type: ignore[no-untyped-call]
    raw = bytes(doc.tobytes())  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return raw


def test_gold_benchmark_meets_recall_locator_and_api_gates(tmp_path: Path) -> None:
    gold_path = Path(__file__).resolve().parents[1] / "fixtures" / "retrieval" / "gold.jsonl"
    questions = load_gold_questions(gold_path)
    assert len(questions) >= 30

    settings = Settings(data_root=tmp_path / "projects")
    proj_svc = ProjectService(settings, repo_root=tmp_path)
    proj = proj_svc.create_project(
        slug="m3-bench",
        display_name="M3 RAG Benchmark",
        objective="Hybrid retrieval evaluation across multi-paper CSI corpus",
    )
    proj_root = settings.resolved_data_root(tmp_path) / "m3-bench"
    repo = ProjectRepository(proj_root / "database" / "research.sqlite", project_id=proj.project_id)
    repo.ensure_ready()

    for idx, (title, paras) in enumerate(_corpus_papers(), start=1):
        pdf_bytes = _make_pdf(title, paras)
        sha, _ = put_blob_bytes(proj_root / "sources" / "blobs", pdf_bytes)
        art = ArtifactRecord(
            artifact_id=new_uuid(),
            kind="acquired_pdf",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(pdf_bytes),
            schema_version=1,
            producer_stage="STG-07",
            created_at=utc_now(),
        )
        repo.register_source_file(
            artifact=art,
            source_type="pdf",
            access_status="open_access",
            origin=f"https://example.org/paper-{idx}.pdf",
            license_name="cc-by",
            paper_id=None,
        )

    retrieval = RetrievalService(project_root=proj_root, research_db_path=repo.db_path)
    rebuild_res = retrieval.rebuild_collection_index(collection_name=LITERATURE_COLLECTION)
    assert rebuild_res.source_count == 4
    assert rebuild_res.chunk_count >= 4

    report = evaluate_retrieval_benchmark(retrieval, questions, gold_path=str(gold_path))
    by_mode = {m.mode: m for m in report.comparisons}
    hr = by_mode["hybrid_rerank"]
    assert hr.answerable_questions == 30
    assert hr.unanswerable_questions == 6
    assert hr.recall_at_10 >= 0.85
    assert hr.locator_integrity_rate == 1.0
    assert hr.negative_rejection_rate >= 0.80

    # Exercise M3 FastAPI endpoints end-to-end
    token_value = "test-only-m3-boot"  # noqa: S105
    app = create_app(settings, bootstrap_token=token_value, repo_root=tmp_path)
    client = TestClient(app)
    boot = client.post(
        "/api/v1/auth/bootstrap",
        json={"bootstrap_token": token_value},
        headers={"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
    )
    assert boot.status_code == 200
    csrf = boot.json()["csrf_token"]
    hdrs = {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf}

    st_resp = client.get("/api/v1/projects/m3-bench/retrieval/status", headers={"Host": "127.0.0.1:8765"})
    assert st_resp.status_code == 200
    assert st_resp.json()["collections"][0]["chunk_count"] == rebuild_res.chunk_count

    search_resp = client.post(
        "/api/v1/projects/m3-bench/retrieval/search",
        json={"query": "802.11ax phase sanitization Intel 5300 200 Hz", "mode": "hybrid_rerank", "top_k": 5},
        headers=hdrs,
    )
    assert search_resp.status_code == 200
    sdata = search_resp.json()
    assert sdata["insufficient_evidence"] is False
    assert len(sdata["hits"]) >= 1
    first_chunk_id = sdata["hits"][0]["chunk_id"]

    ctx_resp = client.get(
        f"/api/v1/projects/m3-bench/retrieval/chunks/{first_chunk_id}/context",
        headers={"Host": "127.0.0.1:8765"},
    )
    assert ctx_resp.status_code == 200
    assert len(ctx_resp.json()["items"]) >= 1

    neg_resp = client.post(
        "/api/v1/projects/m3-bench/retrieval/search",
        json={"query": "quantum chromodynamics lattice spacing quark gluon plasma", "mode": "hybrid_rerank"},
        headers=hdrs,
    )
    assert neg_resp.status_code == 200
    assert neg_resp.json()["insufficient_evidence"] is True
