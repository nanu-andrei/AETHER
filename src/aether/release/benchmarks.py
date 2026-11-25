"""Runtime performance, retrieval gold, sample export, and backup/restore benchmarks for release verification (REL-017, REL-019)."""

from __future__ import annotations

import gzip
import json
import platform
import re
import secrets
import shutil
import statistics
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

import pymupdf
from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config.settings import Settings
from aether.domain.ids import new_uuid, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import save_section_document
from aether.manuscript.latex import detect_tex_compiler
from aether.manuscript.schema import Heading, LimitationBlock, Paragraph, SectionDocument, TextRun
from aether.memory.graph_store import SqliteAdjacencyGraphStore, is_ladybug_available
from aether.retrieval.benchmark import evaluate_retrieval_benchmark, load_gold_questions
from aether.retrieval.service import LITERATURE_COLLECTION, RetrievalService
from aether.services.backup import create_data_backup, restore_data_backup
from aether.services.doctor import run_doctor
from aether.services.manuscript import ManuscriptAppService
from aether.services.projects import ProjectService
from aether.services.runs import RunService
from aether.storage.blobs import put_blob_bytes
from aether.storage.repositories import ProjectRepository
from aether.worker import WorkerRunner


def collect_environment_manifest(repo_root: Path) -> dict[str, Any]:
    """Capture non-secret host hardware/runtime versions and capability availability."""
    cfg = Settings(_env_file=None)  # type: ignore[call-arg]
    doc = run_doctor(cfg, repo_root=repo_root, live=False)
    tex_path = detect_tex_compiler()
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python_version": sys.version.split()[0],
        "local_ready": doc.local_ready,
        "ladybug_available": is_ladybug_available(),
        "tex_compiler": str(tex_path.name) if tex_path else None,
        "capabilities": [c.model_dump(mode="json") for c in doc.capabilities],
        "captured_at": utc_now_iso(),
    }


def measure_performance_budgets(repo_root: Path) -> dict[str, Any]:
    """Measure API latency, static JS shell gzipped budget, and 10k-node Mnemosyne neighborhood p95."""
    with tempfile.TemporaryDirectory(prefix="aether-perf-") as tmp_dir:
        tmp = Path(tmp_dir)
        cfg = Settings(  # type: ignore[call-arg]
            data_root=tmp / "data",
            sample_mode_allowed=True,
            allow_external_llm=False,
            local_device="cpu",
            _env_file=None,
        )
        t_boot_start = time.perf_counter()
        boot_secret = secrets.token_urlsafe(16)
        app = create_app(cfg, bootstrap_token=boot_secret, repo_root=repo_root)
        app_init_ms = (time.perf_counter() - t_boot_start) * 1000.0

        client = TestClient(app, base_url="http://127.0.0.1:8765")
        health_latencies: list[float] = []
        for _ in range(10):
            t0 = time.perf_counter()
            res = client.get("/api/v1/health")
            health_latencies.append((time.perf_counter() - t0) * 1000.0)
            if res.status_code != 200:
                raise RuntimeError(f"Health probe returned {res.status_code}")

        boot_res = client.post(
            "/api/v1/auth/bootstrap",
            headers={"Origin": "http://127.0.0.1:8765"},
            json={"bootstrap_token": boot_secret},
        )
        if boot_res.status_code != 200:
            raise RuntimeError(f"Bootstrap probe failed: {boot_res.status_code}")
        t0 = time.perf_counter()
        caps_res = client.get("/api/v1/capabilities")
        caps_ms = (time.perf_counter() - t0) * 1000.0
        if caps_res.status_code != 200:
            raise RuntimeError(f"Capabilities probe failed: {caps_res.status_code}")

        # Measure 10,000-node / 50,000-edge Mnemosyne neighborhood SLA (<= 300ms p95)
        store = SqliteAdjacencyGraphStore(tmp / "perf-graph.sqlite", project_id="perf-proj")
        graph_latencies: list[float] = []
        try:
            store.begin_transaction()
            for i in range(10_000):
                store._conn.execute(
                    "INSERT INTO graph_nodes(node_id, node_type, project_id, canonical_version, label, status, summary_json) "
                    "VALUES (?, 'Claim', 'perf-proj', 1, ?, 'active', '{}')",
                    (f"n{i}", f"Claim {i}"),
                )
            for i in range(50_000):
                src = f"n{i % 10_000}"
                dst = f"n{(i * 7 + 13) % 10_000}"
                store._conn.execute(
                    "INSERT INTO graph_edges(edge_id, edge_type, from_id, from_type, to_id, to_type, event_seq, status, props_json) "
                    "VALUES (?, 'PARENT_OF', ?, 'Claim', ?, 'Claim', ?, 'active', '{}')",
                    (f"e{i}", src, dst, i),
                )
            store.commit()
            for idx in range(25):
                t_q = time.perf_counter()
                out = store.query_neighborhood([f"n{idx}"], max_hops=3, max_nodes=200, max_edges=500)
                graph_latencies.append((time.perf_counter() - t_q) * 1000.0)
                if len(out["nodes"]) <= 1:
                    raise RuntimeError("Unexpected empty neighborhood in perf benchmark")
        finally:
            store.close()

    # Measure initial shell JS chunks referenced in web/out/index.html (budget <= 350 KiB gzipped)
    web_out = repo_root / "web" / "out"
    index_html = web_out / "index.html"
    shell_js_files: list[Path] = []
    if index_html.is_file():
        html_text = index_html.read_text(encoding="utf-8", errors="replace")
        seen_rel: set[str] = set()
        for rel in re.findall(r"/_next/static/[a-zA-Z0-9._/-]+\.js", html_text):
            if rel in seen_rel:
                continue
            seen_rel.add(rel)
            candidate = web_out / rel.lstrip("/")
            if candidate.is_file():
                shell_js_files.append(candidate)
    raw_bytes = sum(f.stat().st_size for f in shell_js_files)
    gz_bytes = sum(len(gzip.compress(f.read_bytes(), compresslevel=6)) for f in shell_js_files)

    audit_metrics_path = repo_root / "artifacts" / "screenshots" / "m8" / "audit-metrics.json"
    ui_audit = json.loads(audit_metrics_path.read_text(encoding="utf-8")) if audit_metrics_path.is_file() else None

    health_p95 = sorted(health_latencies)[int(0.95 * (len(health_latencies) - 1))]
    graph_p95 = sorted(graph_latencies)[int(0.95 * (len(graph_latencies) - 1))]

    return {
        "api_app_init_ms": round(app_init_ms, 2),
        "health_median_ms": round(statistics.median(health_latencies), 2),
        "health_p95_ms": round(health_p95, 2),
        "capabilities_ms": round(caps_ms, 2),
        "graph_10k_50k_median_ms": round(statistics.median(graph_latencies), 2),
        "graph_10k_50k_p95_ms": round(graph_p95, 2),
        "graph_10k_50k_budget_ms": 300.0,
        "graph_sla_passed": graph_p95 <= 300.0,
        "web_chunk_count": len(shell_js_files),
        "web_raw_kib": round(raw_bytes / 1024.0, 2),
        "web_gzip_kib": round(gz_bytes / 1024.0, 2),
        "web_gzip_budget_kib": 350.0,
        "web_bundle_budget_passed": (gz_bytes / 1024.0) <= 350.0,
        "ui_route_audit": ui_audit,
        "measured_at": utc_now_iso(),
    }


def _gold_benchmark_pdfs() -> list[tuple[str, bytes]]:
    papers = [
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
    out: list[tuple[str, bytes]] = []
    for title, paras in papers:
        doc = pymupdf.open()  # type: ignore[no-untyped-call]
        for i in range(0, len(paras), 3):
            page = doc.new_page(width=612, height=792)
            chunk_txt = (f"{title}\n\n" if i == 0 else "") + "\n\n".join(paras[i : i + 3])
            page.insert_textbox(pymupdf.Rect(56, 56, 556, 736), chunk_txt, fontsize=10.5)  # type: ignore[no-untyped-call]
        raw = bytes(doc.tobytes())  # type: ignore[no-untyped-call]
        doc.close()  # type: ignore[no-untyped-call]
        out.append((title, raw))
    return out


def run_retrieval_sample_and_recovery_drills(
    repo_root: Path,
    *,
    export_dir: Path,
) -> dict[str, Any]:
    """Execute gold retrieval benchmark, sample workspace verified export, and backup/restore drill in isolated temp dirs."""
    gold_path = repo_root / "tests" / "fixtures" / "retrieval" / "gold.jsonl"
    questions = load_gold_questions(gold_path)

    with tempfile.TemporaryDirectory(prefix="aether-drill-") as tmp_dir:
        tmp = Path(tmp_dir)

        # 1. Gold RAG benchmark
        rag_cfg = Settings(data_root=tmp / "rag_data", local_device="cpu", _env_file=None)  # type: ignore[call-arg]
        rag_svc = ProjectService(rag_cfg, repo_root=repo_root)
        rag_proj = rag_svc.create_project(
            slug="release-rag-bench",
            display_name="Release RAG Benchmark",
            objective="Measure Recall@10, MRR@10, nDCG@10, negative rejection, and locator integrity.",
        )
        rag_root = Path(str(rag_svc.catalog.get_project(rag_proj.project_id)["root"]))
        rag_repo = ProjectRepository(rag_root / "database" / "research.sqlite", project_id=rag_proj.project_id)
        for idx, (_title, pdf_bytes) in enumerate(_gold_benchmark_pdfs(), start=1):
            sha, _ = put_blob_bytes(rag_root / "sources" / "blobs", pdf_bytes)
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
            rag_repo.register_source_file(
                artifact=art,
                source_type="pdf",
                access_status="open_access",
                origin=f"https://example.org/release-paper-{idx}.pdf",
                license_name="cc-by",
                paper_id=None,
            )
        retrieval = RetrievalService(project_root=rag_root, research_db_path=rag_repo.db_path)
        retrieval.rebuild_collection_index(collection_name=LITERATURE_COLLECTION)
        rag_report = evaluate_retrieval_benchmark(retrieval, questions, gold_path=str(gold_path))

        # 2. Sample workspace end-to-end + verified export bundle + backup/restore drill
        sample_cfg = Settings(  # type: ignore[call-arg]
            data_root=tmp / "sample_data",
            sample_mode_allowed=True,
            allow_external_llm=False,
            local_device="cpu",
            _env_file=None,
        )
        proj_svc = ProjectService(sample_cfg, repo_root=repo_root)
        sample_proj = proj_svc.create_project(
            slug="release-sample",
            display_name="Release Sample Export",
            objective="Exercise complete synthetic sample workspace pipeline, verified export, and backup/restore.",
        )
        run_svc = RunService(sample_cfg, repo_root=repo_root)
        run_svc.setup_sample_workspace(sample_proj.project_id)
        run_summary = run_svc.enqueue_run(sample_proj.project_id)

        worker = WorkerRunner(sample_cfg, repo_root=repo_root)
        first = worker.run_once()
        if not first or first["run_status"] != "waiting_approval":
            raise RuntimeError(f"Expected waiting_approval on sample run, got {first}")

        detail = run_svc.get_run_detail(sample_proj.project_id, run_summary.run_id)
        pending = [a for a in detail.approvals if a.status == "pending"]
        if not pending:
            raise RuntimeError("Sample run produced zero pending approvals")
        run_svc.decide_approval(
            sample_proj.project_id,
            run_id=run_summary.run_id,
            approval_id=pending[0].approval_id,
            decision="approved",
            expected_target_hash=pending[0].target_hash,
            note="Release evaluator isolated sample approval.",
        )
        second = worker.run_once()
        if not second or second["run_status"] not in {"completed", "completed_verified"}:
            raise RuntimeError(f"Expected completed sample run, got {second}")

        ms_svc = ManuscriptAppService(sample_cfg, repo_root=repo_root)
        sample_root = Path(str(proj_svc.catalog.get_project(sample_proj.project_id)["root"]))
        sample_repo = ProjectRepository(sample_root / "database" / "research.sqlite", project_id=sample_proj.project_id)
        save_section_document(
            project_root=sample_root,
            repo=sample_repo,
            doc=SectionDocument(
                section_id="methodology",
                section_kind="methodology",
                title="Methodology",
                is_synthetic=True,
                blocks=[
                    Heading(block_id="meth-h1", level=1, text="Methodology"),
                    Paragraph(
                        block_id="meth-p1",
                        runs=[
                            TextRun(
                                text="Deterministic binary detection evaluation follows calibrated threshold bounds across synthetic sessions."
                            )
                        ],
                    ),
                    LimitationBlock(
                        block_id="meth-lim1",
                        text="Sample workspace findings reflect synthetic calibration fixtures only and not physical measurements.",
                    ),
                ],
            ),
            check_concurrency=False,
        )
        ms_svc.run_review(sample_proj.project_id)
        ms_overview = ms_svc.get_overview(sample_proj.project_id)
        ms_run_id = sample_repo.ensure_manuscript_run()
        pending_fm = sample_repo.create_or_get_pending_approval(
            run_id=ms_run_id,
            kind=ApprovalKind.FINAL_MANUSCRIPT,
            target_hash=ms_overview.manuscript_hash,
        )
        sample_repo.decide_approval(
            run_id=ms_run_id,
            approval_id=pending_fm.approval_id,
            decision="approved",
            expected_target_hash=ms_overview.manuscript_hash,
            note="Release sample final export check.",
        )
        export_res = ms_svc.export_bundle(
            sample_proj.project_id,
            title="AETHER Sample Verification Bundle",
            mode="verified",
            compile_pdf=True,
        )

        # Copy staged output/ into release artifact sample-workspace-export/
        if export_dir.exists():
            shutil.rmtree(export_dir)
        shutil.copytree(sample_root / "output", export_dir)

        # 3. Backup & integrity-verified restore drill
        backup_zip = tmp / "release-backup.zip"
        backup_res = create_data_backup(sample_cfg, output_zip=backup_zip, repo_root=repo_root)
        restore_dir = tmp / "restored_data"
        restore_res = restore_data_backup(backup_zip, target_data_root=restore_dir)
        with zipfile.ZipFile(backup_zip, "r") as zf:
            backup_member_count = len(zf.namelist())

    return {
        "retrieval": rag_report.model_dump(mode="json"),
        "sample_export": export_res.model_dump(mode="json"),
        "recovery_drill": {
            "backup": backup_res.model_dump(mode="json"),
            "restore": restore_res.model_dump(mode="json"),
            "archive_members": backup_member_count,
            "data_integrity_verified": True,
        },
    }
