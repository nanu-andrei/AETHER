"""Machine-verifiable release gate evaluator enforcing Ch. 24 and Ch. 27 contracts."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class Verdict(StrEnum):
    PASS = "PASS"  # noqa: S105
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"
    NOT_RUN = "NOT_RUN"


class GateResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    verdict: Verdict
    source_fingerprint: str
    evidence: list[dict[str, str]] = Field(default_factory=list)
    reason: str = ""


class ReleaseEvaluationReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ready: bool
    source_fingerprint: str
    required_count: int
    passed_count: int
    failed_ids: list[str]
    blocked_ids: list[str]
    not_run_ids: list[str]
    errors: list[str]


def load_mandatory_requirement_ids(
    *,
    requirements_yaml_path: Path,
    requirements_json_path: Path | None = None,
) -> set[str]:
    """Load and cross-check mandatory requirement IDs from YAML and optional starter JSON."""
    yaml_data = yaml.safe_load(requirements_yaml_path.read_text(encoding="utf-8"))
    if not isinstance(yaml_data, dict) or not isinstance(yaml_data.get("requirements"), list):
        raise ValueError("Invalid requirements.yaml structure")

    seen: set[str] = set()
    mandatory: set[str] = set()
    for row in yaml_data["requirements"]:
        req_id = str(row["id"])
        if req_id in seen:
            raise ValueError(f"Duplicate requirement ID in requirements.yaml: {req_id}")
        seen.add(req_id)
        if row.get("mandatory") is True:
            mandatory.add(req_id)

    if requirements_json_path is not None and requirements_json_path.is_file():
        json_data = json.loads(requirements_json_path.read_text(encoding="utf-8"))
        for row in json_data.get("requirements", []):
            req_id = str(row["id"])
            if row.get("mandatory") is True and req_id not in mandatory:
                raise ValueError(
                    f"Mandatory requirement {req_id} in requirements.json is missing from requirements.yaml"
                )
    return mandatory


def evaluate_release(
    required_ids: set[str],
    results: list[GateResult],
    *,
    expected_fingerprint: str,
    report_root: Path,
) -> ReleaseEvaluationReport:
    """Apply strict AND gate reduction verifying non-empty hashed local evidence."""
    errors: list[str] = []
    seen_ids: set[str] = set()
    by_id: dict[str, GateResult] = {}
    for res in results:
        if res.id in seen_ids:
            errors.append(f"Duplicate gate result for {res.id}")
        seen_ids.add(res.id)
        by_id[res.id] = res

    if not required_ids:
        errors.append("No mandatory requirement IDs defined")

    passed_count = 0
    failed_ids: list[str] = []
    blocked_ids: list[str] = []
    not_run_ids: list[str] = []
    resolved_root = report_root.resolve()

    for gate_id in sorted(required_ids):
        gate_result = by_id.get(gate_id)
        if gate_result is None:
            not_run_ids.append(gate_id)
            errors.append(f"{gate_id}: missing result")
            continue
        if gate_result.source_fingerprint != expected_fingerprint:
            failed_ids.append(gate_id)
            errors.append(f"{gate_id}: stale source fingerprint")
            continue
        if gate_result.verdict == Verdict.PASS:
            if not gate_result.evidence:
                failed_ids.append(gate_id)
                errors.append(f"{gate_id}: PASS without evidence")
                continue
            evidence_ok = True
            for item in gate_result.evidence:
                rel = item.get("path", "")
                expected_hash = item.get("sha256", "")
                target = (resolved_root / rel).resolve()
                if not target.is_relative_to(resolved_root) or not target.is_file():
                    errors.append(f"{gate_id}: missing or escaping evidence path {rel!r}")
                    evidence_ok = False
                    break
                actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
                if actual_hash != expected_hash:
                    errors.append(f"{gate_id}: evidence SHA-256 mismatch for {rel!r}")
                    evidence_ok = False
                    break
            if evidence_ok:
                passed_count += 1
            else:
                failed_ids.append(gate_id)
        elif gate_result.verdict == Verdict.FAIL:
            failed_ids.append(gate_id)
        elif gate_result.verdict == Verdict.BLOCKED:
            blocked_ids.append(gate_id)
        else:
            not_run_ids.append(gate_id)

    ready = (
        not errors
        and len(required_ids) > 0
        and passed_count == len(required_ids)
        and not failed_ids
        and not blocked_ids
        and not not_run_ids
    )
    return ReleaseEvaluationReport(
        ready=ready,
        source_fingerprint=expected_fingerprint,
        required_count=len(required_ids),
        passed_count=passed_count,
        failed_ids=failed_ids,
        blocked_ids=blocked_ids,
        not_run_ids=not_run_ids,
        errors=errors,
    )


def compute_source_fingerprint(paths: list[Path], *, root: Path) -> str:
    """Compute canonical SHA-256 over key source, lock, and config files."""
    hasher = hashlib.sha256()
    root_resolved = root.resolve()
    for file_path in sorted(paths):
        resolved = file_path.resolve()
        if resolved.is_file():
            rel = resolved.relative_to(root_resolved).as_posix()
            hasher.update(rel.encode("utf-8"))
            hasher.update(b"\x00")
            hasher.update(hashlib.sha256(resolved.read_bytes()).hexdigest().encode("ascii"))
            hasher.update(b"\n")
    return hasher.hexdigest()
