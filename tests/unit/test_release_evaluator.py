"""Tests for strict AND release evaluator rules."""

from __future__ import annotations

import hashlib
from pathlib import Path

from aether.release import GateResult, Verdict, evaluate_release


def test_release_evaluator_rejects_blocked_stale_missing_and_bad_hash(tmp_path: Path) -> None:
    ev_file = tmp_path / "report.xml"
    ev_file.write_text("<testsuite/>", encoding="utf-8")
    digest = hashlib.sha256(ev_file.read_bytes()).hexdigest()

    required = {"REL-001", "REL-002"}
    # Blocked gate prevents release
    res_blocked = evaluate_release(
        required,
        [
            GateResult(id="REL-001", verdict=Verdict.PASS, source_fingerprint="fp1", evidence=[{"path": "report.xml", "sha256": digest}]),
            GateResult(id="REL-002", verdict=Verdict.BLOCKED, source_fingerprint="fp1", reason="blocked"),
        ],
        expected_fingerprint="fp1",
        report_root=tmp_path,
    )
    assert res_blocked.ready is False
    assert res_blocked.blocked_ids == ["REL-002"]

    # Stale fingerprint rejected
    res_stale = evaluate_release(
        {"REL-001"},
        [GateResult(id="REL-001", verdict=Verdict.PASS, source_fingerprint="old", evidence=[{"path": "report.xml", "sha256": digest}])],
        expected_fingerprint="new",
        report_root=tmp_path,
    )
    assert res_stale.ready is False

    # Hash mismatch rejected
    res_bad_hash = evaluate_release(
        {"REL-001"},
        [GateResult(id="REL-001", verdict=Verdict.PASS, source_fingerprint="fp1", evidence=[{"path": "report.xml", "sha256": "0" * 64}])],
        expected_fingerprint="fp1",
        report_root=tmp_path,
    )
    assert res_bad_hash.ready is False

    # Valid complete pass succeeds
    res_ok = evaluate_release(
        {"REL-001"},
        [GateResult(id="REL-001", verdict=Verdict.PASS, source_fingerprint="fp1", evidence=[{"path": "report.xml", "sha256": digest}])],
        expected_fingerprint="fp1",
        report_root=tmp_path,
    )
    assert res_ok.ready is True
    assert res_ok.passed_count == 1
