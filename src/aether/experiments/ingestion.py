"""Read-only AST-only code, data dictionary, sensitivity/PII scan, and experiment log ingestion (STG-02)."""

from __future__ import annotations

import ast
import json
import logging
import re
from pathlib import Path

import pandas as pd

from aether.domain.errors import SecurityBoundaryError
from aether.domain.ids import new_uuid, sha256_bytes, utc_now
from aether.domain.schemas import ArtifactRecord, StrictRecord
from aether.storage.blobs import put_blob_bytes
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository

logger = logging.getLogger(__name__)

_IGNORED_DIRS: frozenset[str] = frozenset({".git", ".venv", "__pycache__", "node_modules", ".pytest_cache"})
_FORBIDDEN_FILENAMES: frozenset[str] = frozenset({".env", ".env.local", "id_rsa"})
_FORBIDDEN_SUFFIXES: frozenset[str] = frozenset({".exe", ".dll", ".pyd", ".so", ".key", ".pem", ".pyc"})
_PII_COL_RE = re.compile(r"(?:email|phone|mobile|ssn|social_security|passport|credit_card|address|patient_name)", re.IGNORECASE)
_MAX_SCAN_BYTES = 25 * 1024 * 1024


class CodeFileInventory(StrictRecord):
    relative_path: str
    sha256: str
    bytes: int
    line_count: int
    functions: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    imports: tuple[str, ...] = ()
    syntax_valid: bool = True


class DatasetColumnSummary(StrictRecord):
    name: str
    dtype: str
    missing_count: int
    numeric_min: float | None = None
    numeric_max: float | None = None


class DatasetInventory(StrictRecord):
    relative_path: str
    sha256: str
    bytes: int
    row_count: int
    columns: tuple[DatasetColumnSummary, ...] = ()
    pii_flagged_columns: tuple[str, ...] = ()
    source_id: str | None = None


class ResearchInventoryReport(StrictRecord):
    project_id: str
    code_files: tuple[CodeFileInventory, ...] = ()
    datasets: tuple[DatasetInventory, ...] = ()
    experiment_logs: tuple[str, ...] = ()
    sensitivity_flags: tuple[str, ...] = ()
    missing_metadata: tuple[str, ...] = ()


def inspect_python_ast_readonly(path: Path, rel_path: str, raw: bytes) -> CodeFileInventory:
    """Parse Python source strictly via stdlib ast.parse; NEVER execute or import code."""
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    functions: list[str] = []
    classes: list[str] = []
    imports: list[str] = []
    syntax_ok = True
    try:
        tree = ast.parse(text, filename=rel_path)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
            elif isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
    except SyntaxError:
        syntax_ok = False

    return CodeFileInventory(
        relative_path=rel_path,
        sha256=sha256_bytes(raw),
        bytes=len(raw),
        line_count=len(lines),
        functions=tuple(dict.fromkeys(functions)),
        classes=tuple(dict.fromkeys(classes)),
        imports=tuple(dict.fromkeys(imports)),
        syntax_valid=syntax_ok,
    )


def scan_research_inventory(
    *,
    project_id: str,
    project_root: Path,
    repo: ProjectRepository,
    register_sources: bool = True,
) -> ResearchInventoryReport:
    """Read-only inventory of project/original_work generating data dictionaries and PII sensitivity flags."""
    orig_dir = safe_resolve_under(project_root, "original_work")
    orig_dir.mkdir(parents=True, exist_ok=True)
    blobs_root = safe_resolve_under(project_root, "sources/blobs")

    code_files: list[CodeFileInventory] = []
    datasets: list[DatasetInventory] = []
    exp_logs: list[str] = []
    sensitivity_flags: list[str] = []
    missing_metadata: list[str] = []

    for candidate in sorted(orig_dir.rglob("*")):
        if candidate.is_symlink():
            raise SecurityBoundaryError(f"Symlink rejected in original_work: {candidate.name}", code="symlink_escape_rejected")
        if not candidate.is_file():
            continue
        rel_parts = candidate.relative_to(project_root).parts
        if any(p in _IGNORED_DIRS for p in rel_parts):
            continue
        fname_lower = candidate.name.lower()
        if fname_lower in _FORBIDDEN_FILENAMES or candidate.suffix.lower() in _FORBIDDEN_SUFFIXES:
            sensitivity_flags.append(f"Skipped sensitive/binary artifact: {candidate.name}")
            continue
        if candidate.stat().st_size > _MAX_SCAN_BYTES:
            missing_metadata.append(f"Oversized file omitted from scan (>25 MB): {candidate.name}")
            continue

        rel_str = candidate.relative_to(project_root).as_posix()
        raw = candidate.read_bytes()
        sha = sha256_bytes(raw)

        if candidate.suffix.lower() == ".py":
            info = inspect_python_ast_readonly(candidate, rel_str, raw)
            code_files.append(info)
            if register_sources:
                put_blob_bytes(blobs_root, raw)
                art = ArtifactRecord(
                    artifact_id=new_uuid(),
                    kind="original_code",
                    relative_path=f"sources/blobs/{sha[:2]}/{sha}",
                    sha256=sha,
                    bytes=len(raw),
                    schema_version=1,
                    producer_stage="STG-02",
                    created_at=utc_now(),
                )
                try:
                    repo.register_source_file(
                        artifact=art,
                        source_type="original_work",
                        access_status="local_user_supplied",
                        origin=rel_str,
                        license_name=None,
                    )
                except Exception as exc:
                    logger.warning("Skipping duplicate/unregistered source %s: %s", rel_str, exc)
        elif candidate.suffix.lower() == ".csv":
            df = pd.read_csv(candidate)
            cols: list[DatasetColumnSummary] = []
            pii_cols: list[str] = []
            for col in df.columns:
                col_str = str(col)
                missing_cnt = int(df[col].isna().sum())
                num_min: float | None = None
                num_max: float | None = None
                if pd.api.types.is_numeric_dtype(df[col]):
                    clean_num = pd.to_numeric(df[col], errors="coerce").dropna()
                    if not clean_num.empty:
                        num_min = float(clean_num.min())
                        num_max = float(clean_num.max())
                cols.append(
                    DatasetColumnSummary(
                        name=col_str,
                        dtype=str(df[col].dtype),
                        missing_count=missing_cnt,
                        numeric_min=num_min,
                        numeric_max=num_max,
                    )
                )
                if _PII_COL_RE.search(col_str):
                    pii_cols.append(col_str)
                    sensitivity_flags.append(f"Potential PII column '{col_str}' in {rel_str}: keep external_data_scope blocked unless scrubbed/approved.")

            src_id: str | None = None
            if register_sources:
                summary_text = json.dumps(
                    {
                        "relative_path": rel_str,
                        "row_count": int(len(df)),
                        "columns": [c.model_dump(mode="json") for c in cols],
                    },
                    indent=2,
                ).encode("utf-8")
                s_sha, _ = put_blob_bytes(blobs_root, summary_text)
                art = ArtifactRecord(
                    artifact_id=new_uuid(),
                    kind="dataset_dictionary",
                    relative_path=f"sources/blobs/{s_sha[:2]}/{s_sha}",
                    sha256=s_sha,
                    bytes=len(summary_text),
                    schema_version=1,
                    producer_stage="STG-02",
                    created_at=utc_now(),
                )
                try:
                    src = repo.register_source_file(
                        artifact=art,
                        source_type="original_work",
                        access_status="local_user_supplied",
                        origin=rel_str,
                        license_name=None,
                    )
                    src_id = str(src["source_id"])
                except Exception:
                    src_id = None

            datasets.append(
                DatasetInventory(
                    relative_path=rel_str,
                    sha256=sha,
                    bytes=len(raw),
                    row_count=int(len(df)),
                    columns=tuple(cols),
                    pii_flagged_columns=tuple(pii_cols),
                    source_id=src_id,
                )
            )
        elif candidate.suffix.lower() in {".log", ".txt", ".json"}:
            exp_logs.append(rel_str)

    if not datasets and not code_files:
        missing_metadata.append("No original_work datasets or Python source files detected yet.")

    return ResearchInventoryReport(
        project_id=project_id,
        code_files=tuple(code_files),
        datasets=tuple(datasets),
        experiment_logs=tuple(exp_logs),
        sensitivity_flags=tuple(dict.fromkeys(sensitivity_flags)),
        missing_metadata=tuple(missing_metadata),
    )
