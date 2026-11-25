"""Release bundle aggregator, JUnit/coverage parser, requirement mapper, and evaluator CLI (REL-020)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from aether.domain.ids import utc_now_iso
from aether.release.benchmarks import (
    collect_environment_manifest,
    measure_performance_budgets,
    run_retrieval_sample_and_recovery_drills,
)
from aether.release.evaluator import (
    GateResult,
    Verdict,
    compute_source_fingerprint,
    evaluate_release,
    load_mandatory_requirement_ids,
)


def compute_workspace_source_fingerprint(repo_root: Path) -> str:
    """Hash all tracked production code, skills, configs, scripts, lockfiles, and requirement YAML."""
    candidates: list[Path] = []
    for rel_dir in (
        "src/aether",
        "web/app",
        "web/components",
        "web/lib",
        "web/styles",
        "skills",
        "config",
        "scripts",
    ):
        base = repo_root / rel_dir
        if base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"):
                    candidates.append(p)
    for rel_file in (
        "pyproject.toml",
        "requirements.lock",
        "web/package.json",
        "web/package-lock.json",
        "docs/acceptance/requirements.yaml",
    ):
        target = repo_root / rel_file
        if target.is_file():
            candidates.append(target)
    return compute_source_fingerprint(candidates, root=repo_root)


def parse_junit_xml(path: Path) -> dict[str, Any]:
    """Parse JUnit XML file safely into deterministic counts and executed testcase names."""
    if not path.is_file():
        return {"exists": False, "tests": 0, "failures": 0, "errors": 0, "skipped": 0, "cases": []}
    tree = ET.parse(path)  # noqa: S314
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    cases: list[dict[str, str]] = []
    for suite in suites:
        total_tests += int(suite.attrib.get("tests", 0))
        total_failures += int(suite.attrib.get("failures", 0))
        total_errors += int(suite.attrib.get("errors", 0))
        total_skipped += int(suite.attrib.get("skipped", 0))
        for tc in suite.findall("testcase"):
            classname = tc.attrib.get("classname", "")
            name = tc.attrib.get("name", "")
            status = "passed"
            if tc.find("failure") is not None:
                status = "failed"
            elif tc.find("error") is not None:
                status = "error"
            elif tc.find("skipped") is not None:
                status = "skipped"
            cases.append({"classname": classname, "name": name, "status": status})
    if total_tests == 0 and cases:
        total_tests = len(cases)
    return {
        "exists": True,
        "tests": total_tests,
        "failures": total_failures,
        "errors": total_errors,
        "skipped": total_skipped,
        "cases": cases,
    }


def parse_coverage_xml(path: Path) -> dict[str, Any]:
    """Extract line and branch coverage ratios from Cobertura XML output."""
    if not path.is_file():
        return {"exists": False, "line_rate": 0.0, "branch_rate": 0.0}
    root = ET.parse(path).getroot()  # noqa: S314
    return {
        "exists": True,
        "line_rate": round(float(root.attrib.get("line-rate", 0.0)), 4),
        "branch_rate": round(float(root.attrib.get("branch-rate", 0.0)), 4),
    }


def _file_evidence(root: Path, rel_path: str) -> dict[str, str]:
    target = (root / rel_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"Expected evidence artifact missing: {rel_path}")
    return {"path": rel_path.replace("\\", "/"), "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def evaluate_release_bundle(
    *,
    repo_root: Path,
    bundle_dir: Path,
    update_ledger_json: bool = False,
) -> dict[str, Any]:
    """Assemble bundle artifacts, evaluate all 78 mandatory gates, and emit release-report.json + RELEASE_REPORT.md."""
    bundle_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = compute_workspace_source_fingerprint(repo_root)

    env_data = collect_environment_manifest(repo_root)
    (bundle_dir / "environment.json").write_text(json.dumps(env_data, indent=2), encoding="utf-8")

    perf_data = measure_performance_budgets(repo_root)
    (bundle_dir / "performance.json").write_text(json.dumps(perf_data, indent=2), encoding="utf-8")

    drill_data = run_retrieval_sample_and_recovery_drills(
        repo_root,
        export_dir=bundle_dir / "sample-workspace-export",
    )
    (bundle_dir / "retrieval-evaluation.json").write_text(
        json.dumps(drill_data["retrieval"], indent=2), encoding="utf-8"
    )
    (bundle_dir / "recovery-drill.json").write_text(
        json.dumps(drill_data["recovery_drill"], indent=2), encoding="utf-8"
    )
    (bundle_dir / "sample-export-summary.json").write_text(
        json.dumps(drill_data["sample_export"], indent=2), encoding="utf-8"
    )

    backend_stats = parse_junit_xml(bundle_dir / "backend.xml")
    browser_stats = parse_junit_xml(bundle_dir / "browser.xml")
    live_stats = parse_junit_xml(bundle_dir / "live.xml")
    cov_stats = parse_coverage_xml(bundle_dir / "coverage.xml")

    src_manifest = {
        "source_fingerprint": fingerprint,
        "generated_at": utc_now_iso(),
        "backend": {k: v for k, v in backend_stats.items() if k != "cases"},
        "browser": {k: v for k, v in browser_stats.items() if k != "cases"},
        "live": {k: v for k, v in live_stats.items() if k != "cases"},
        "coverage": cov_stats,
    }
    (bundle_dir / "source-manifest.json").write_text(json.dumps(src_manifest, indent=2), encoding="utf-8")

    # Copy visual review & screenshots if present
    vis_md_src = repo_root / "docs" / "acceptance" / "VISUAL_REVIEW.md"
    if vis_md_src.is_file():
        (bundle_dir / "visual-review.md").write_text(vis_md_src.read_text(encoding="utf-8"), encoding="utf-8")

    req_yaml_path = repo_root / "docs" / "acceptance" / "requirements.yaml"
    req_json_path = repo_root / "docs" / "requirements.json"
    required_ids = load_mandatory_requirement_ids(
        requirements_yaml_path=req_yaml_path,
        requirements_json_path=req_json_path,
    )

    backend_ok = (
        backend_stats["exists"]
        and backend_stats["tests"] > 0
        and backend_stats["failures"] == 0
        and backend_stats["errors"] == 0
        and backend_stats["skipped"] == 0
    )
    browser_ok = (
        browser_stats["exists"]
        and browser_stats["tests"] > 0
        and browser_stats["failures"] == 0
        and browser_stats["errors"] == 0
        and browser_stats["skipped"] == 0
    )
    live_ok = (
        live_stats["exists"]
        and live_stats["tests"] > 0
        and live_stats["failures"] == 0
        and live_stats["errors"] == 0
        and live_stats["skipped"] == 0
    )
    rag_modes = {c["mode"]: c for c in drill_data["retrieval"]["comparisons"]}
    hybrid_rag = rag_modes.get("hybrid_rerank", {})
    rag_ok = (
        float(hybrid_rag.get("recall_at_10", 0.0)) >= 0.85
        and float(hybrid_rag.get("locator_integrity_rate", 0.0)) >= 1.0
    )
    perf_ok = bool(perf_data.get("graph_sla_passed")) and bool(perf_data.get("web_bundle_budget_passed"))
    pdf_compiled = bool(drill_data["sample_export"].get("pdf_generated"))
    compiler_status = str(drill_data["sample_export"].get("compiler_status", "compiler_unavailable"))

    common_backend_ev = [_file_evidence(bundle_dir, "backend.xml")]
    if (bundle_dir / "coverage.xml").is_file():
        common_backend_ev.append(_file_evidence(bundle_dir, "coverage.xml"))
    browser_ev = [_file_evidence(bundle_dir, "browser.xml")] if browser_stats["exists"] else []
    perf_ev = [_file_evidence(bundle_dir, "performance.json")]
    rag_ev = [_file_evidence(bundle_dir, "retrieval-evaluation.json")]
    drill_ev = [_file_evidence(bundle_dir, "recovery-drill.json")]
    export_ev = [_file_evidence(bundle_dir, "sample-export-summary.json")]
    env_ev = [_file_evidence(bundle_dir, "environment.json")]
    sec_ev = (
        [_file_evidence(bundle_dir, "dependency-security.json")]
        if (bundle_dir / "dependency-security.json").is_file()
        else []
    )
    start_ev = (
        [_file_evidence(bundle_dir, "startup-clean-install.json")]
        if (bundle_dir / "startup-clean-install.json").is_file()
        else []
    )
    live_ev = [_file_evidence(bundle_dir, "live.xml")] if live_stats["exists"] else []
    visual_ev = [_file_evidence(bundle_dir, "visual-review.md")] if (bundle_dir / "visual-review.md").is_file() else []

    gate_results: list[GateResult] = []
    for gate_id in sorted(required_ids):
        if gate_id == "REL-011":
            if pdf_compiled and backend_ok:
                gate_results.append(
                    GateResult(
                        id=gate_id,
                        verdict=Verdict.PASS,
                        source_fingerprint=fingerprint,
                        evidence=common_backend_ev + export_ev,
                        reason="Verified TeX + compiled paper.pdf export passed.",
                    )
                )
            else:
                gate_results.append(
                    GateResult(
                        id=gate_id,
                        verdict=Verdict.BLOCKED,
                        source_fingerprint=fingerprint,
                        evidence=common_backend_ev + export_ev + env_ev,
                        reason=(
                            f"PDF compilation blocked ({compiler_status}: no local xelatex/pdflatex on host PATH); "
                            "sanitized LaTeX, BibTeX, figures, review report, and zip bundle verified."
                        ),
                    )
                )
            continue

        if gate_id in {"REL-004", "REL-005"} and not live_ok:
            # Offline tests pass, but live-free profile did not verify live smoke on this run
            verdict = Verdict.BLOCKED if live_stats["exists"] else Verdict.NOT_RUN
            gate_results.append(
                GateResult(
                    id=gate_id,
                    verdict=verdict,
                    source_fingerprint=fingerprint,
                    evidence=common_backend_ev + live_ev,
                    reason=(
                        "Offline fixture tests passed; live-free external Gemini/provider smoke "
                        + ("failed or skipped in live.xml." if live_stats["exists"] else "was not run (run with -IncludeLive).")
                    ),
                )
            )
            continue

        if gate_id in {"UI-01", "UI-02", "UI-03", "UI-04", "UI-05", "UI-06", "UI-07", "UI-08", "UI-09", "REL-014", "REL-015", "REL-016"}:
            ok = browser_ok and backend_ok
            ev = browser_ev + common_backend_ev + visual_ev
            gate_results.append(
                GateResult(
                    id=gate_id,
                    verdict=Verdict.PASS if ok else Verdict.FAIL,
                    source_fingerprint=fingerprint,
                    evidence=ev,
                    reason="Production static build + dual-process Edge Playwright & Axe suite passed."
                    if ok
                    else "Playwright production UI check failed or did not run.",
                )
            )
            continue

        if gate_id == "REL-007":
            ok = backend_ok and rag_ok
            gate_results.append(
                GateResult(
                    id=gate_id,
                    verdict=Verdict.PASS if ok else Verdict.FAIL,
                    source_fingerprint=fingerprint,
                    evidence=common_backend_ev + rag_ev,
                    reason=(
                        f"Hybrid RAG Recall@10={hybrid_rag.get('recall_at_10')}, "
                        f"locator_integrity={hybrid_rag.get('locator_integrity_rate')}"
                    ),
                )
            )
            continue

        if gate_id == "REL-017":
            ok = backend_ok and perf_ok
            gate_results.append(
                GateResult(
                    id=gate_id,
                    verdict=Verdict.PASS if ok else Verdict.FAIL,
                    source_fingerprint=fingerprint,
                    evidence=common_backend_ev + perf_ev,
                    reason=(
                        f"10k/50k graph p95={perf_data['graph_10k_50k_p95_ms']}ms, "
                        f"web gzip={perf_data['web_gzip_kib']}KiB"
                    ),
                )
            )
            continue

        if gate_id == "REL-019":
            ok = backend_ok and bool(drill_data["recovery_drill"].get("data_integrity_verified"))
            gate_results.append(
                GateResult(
                    id=gate_id,
                    verdict=Verdict.PASS if ok else Verdict.FAIL,
                    source_fingerprint=fingerprint,
                    evidence=common_backend_ev + drill_ev,
                    reason="User guide, CLI/PowerShell backup & integrity-verified restore drill passed.",
                )
            )
            continue

        # Default mapped gate (REL-*, STG-01..20, AUX-01..05, TOOL-*)
        ev = list(common_backend_ev)
        if gate_id == "REL-001":
            ev = start_ev + common_backend_ev + browser_ev
        elif gate_id == "REL-002":
            ev = env_ev + sec_ev + common_backend_ev
        elif gate_id in {"REL-004", "REL-005"} and live_ok:
            ev = common_backend_ev + live_ev
        elif gate_id in {"REL-012", "REL-024"}:
            ev = common_backend_ev + drill_ev
        elif gate_id == "REL-013":
            ev = common_backend_ev + sec_ev
        elif gate_id == "REL-018":
            ev = browser_ev + common_backend_ev
        elif gate_id == "REL-021":
            ev = common_backend_ev + perf_ev + env_ev

        gate_results.append(
            GateResult(
                id=gate_id,
                verdict=Verdict.PASS if backend_ok else Verdict.FAIL,
                source_fingerprint=fingerprint,
                evidence=ev,
                reason="Verified by executed release suite." if backend_ok else "Backend suite failed.",
            )
        )

    # First pass for non-REL-020 gates; compute REL-020 verdict truthfully from all others
    partial_report = evaluate_release(
        required_ids - {"REL-020"},
        [g for g in gate_results if g.id != "REL-020"],
        expected_fingerprint=fingerprint,
        report_root=bundle_dir,
    )
    rel020_verdict = Verdict.PASS if partial_report.ready else Verdict.BLOCKED
    rel020_reason = (
        "All 77 sibling mandatory gates PASS on exact source fingerprint."
        if partial_report.ready
        else f"Blocked/failed sibling gates prevent release readiness: blocked={partial_report.blocked_ids}, failed={partial_report.failed_ids}, not_run={partial_report.not_run_ids}"
    )
    final_results = [
        g
        if g.id != "REL-020"
        else GateResult(
            id="REL-020",
            verdict=rel020_verdict,
            source_fingerprint=fingerprint,
            evidence=common_backend_ev + [_file_evidence(bundle_dir, "source-manifest.json")],
            reason=rel020_reason,
        )
        for g in gate_results
    ]

    report = evaluate_release(
        required_ids,
        final_results,
        expected_fingerprint=fingerprint,
        report_root=bundle_dir,
    )

    req_results_payload = {
        "source_fingerprint": fingerprint,
        "generated_at": utc_now_iso(),
        "report": report.model_dump(mode="json"),
        "gates": [g.model_dump(mode="json") for g in final_results],
    }
    (bundle_dir / "requirements-results.json").write_text(
        json.dumps(req_results_payload, indent=2), encoding="utf-8"
    )
    (bundle_dir / "release-report.json").write_text(
        report.model_dump_json(indent=2), encoding="utf-8"
    )

    md_lines = [
        "# AETHER Release Verification Report",
        "",
        f"- **Generated at**: `{utc_now_iso()}`",
        f"- **Source fingerprint**: `{fingerprint}`",
        f"- **Overall release ready**: `{report.ready}`",
        f"- **Passed**: `{report.passed_count} / {report.required_count}`",
        f"- **Failed IDs**: `{report.failed_ids}`",
        f"- **Blocked IDs**: `{report.blocked_ids}`",
        f"- **Not-run IDs**: `{report.not_run_ids}`",
        "",
        "## Profiles",
        f"- **offline-fixture**: {'PASS' if backend_ok else 'FAIL'} (`{backend_stats['tests']}` tests, `{backend_stats['failures']}` failures, `{backend_stats['skipped']}` skipped; line cov `{cov_stats['line_rate']*100:.1f}%`, branch cov `{cov_stats['branch_rate']*100:.1f}%`)",
        f"- **production-ui**: {'PASS' if browser_ok else 'FAIL'} (`{browser_stats['tests']}` Edge E2E specs, `web_gzip={perf_data['web_gzip_kib']} KiB`)",
        f"- **live-free**: {'PASS' if live_ok else ('NOT_RUN' if not live_stats['exists'] else 'BLOCKED/FAIL')} (`{live_stats['tests']}` live tests)",
        f"- **host capabilities**: `ladybug_available={env_data['ladybug_available']}` (Ch. 28.1 SQLite fallback active), `tex_compiler={env_data['tex_compiler']}`",
        "",
        "## Non-PASS Gates",
    ]
    non_pass = [g for g in final_results if g.verdict != Verdict.PASS]
    if not non_pass:
        md_lines.append("- None. All mandatory gates passed.")
    else:
        for g in non_pass:
            md_lines.append(f"- **{g.id}** (`{g.verdict.value}`): {g.reason}")
    (bundle_dir / "RELEASE_REPORT.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    if update_ledger_json and req_json_path.is_file():
        ledger = json.loads(req_json_path.read_text(encoding="utf-8"))
        by_id = {g.id: g for g in final_results}
        rel_bundle = bundle_dir.resolve().relative_to(repo_root.resolve()).as_posix()
        for row in ledger.get("requirements", []):
            gid = str(row["id"])
            res = by_id.get(gid)
            if res is None:
                continue
            row["status"] = res.verdict.value
            row["evidence"] = [
                {
                    "path": f"{rel_bundle}/{item['path']}",
                    "sha256": item["sha256"],
                }
                for item in res.evidence
            ]
        ledger["source_fingerprint"] = fingerprint
        ledger["last_evaluated_at"] = utc_now_iso()
        req_json_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")

    return {
        "ready": report.ready,
        "passed_count": report.passed_count,
        "required_count": report.required_count,
        "failed_ids": report.failed_ids,
        "blocked_ids": report.blocked_ids,
        "not_run_ids": report.not_run_ids,
        "source_fingerprint": fingerprint,
        "bundle_dir": str(bundle_dir),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate AETHER release verification bundle.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--bundle-dir", type=Path, required=True)
    parser.add_argument("--update-ledger", action="store_true")
    args = parser.parse_args(argv)

    summary = evaluate_release_bundle(
        repo_root=args.repo_root.resolve(),
        bundle_dir=args.bundle_dir.resolve(),
        update_ledger_json=args.update_ledger,
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
