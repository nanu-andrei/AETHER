"""Deterministic experiment runner hashing source datasets and capturing environment metadata."""

from __future__ import annotations

import inspect
import json
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import sklearn

from aether.domain.ids import sha256_bytes
from aether.experiments.recipes.binary_detection import (
    RECIPE_ID,
    RECIPE_VERSION,
    BinaryDetectionParams,
    binary_detection,
)
from aether.storage.paths import safe_resolve_under


@dataclass(frozen=True)
class ExecutedExperiment:
    recipe_id: str
    recipe_hash: str
    dataset_manifest_hash: str
    params: dict[str, Any]
    environment: dict[str, str]
    metrics: list[dict[str, Any]]
    raw_output: dict[str, Any]


def run_binary_detection_csv(
    *,
    project_root: Path,
    relative_csv_path: str,
    params: BinaryDetectionParams,
    is_synthetic: bool = False,
) -> ExecutedExperiment:
    """Execute reviewed binary_detection recipe on a confined project CSV without modifying input."""
    csv_path = safe_resolve_under(project_root, relative_csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {relative_csv_path}")

    csv_bytes = csv_path.read_bytes()
    dataset_hash = sha256_bytes(csv_bytes)
    recipe_src = inspect.getsource(binary_detection).encode("utf-8")
    recipe_hash = sha256_bytes(f"{RECIPE_ID}:{RECIPE_VERSION}:".encode() + recipe_src)

    df = pd.read_csv(csv_path)
    raw = binary_detection(
        df,
        threshold=params.threshold,
        label_col=params.label_col,
        score_col=params.score_col,
    )

    raw_warnings = raw.get("warnings")
    warning_items = [str(w) for w in raw_warnings] if isinstance(raw_warnings, list) else []
    limitations = [
        f"Evaluated deterministically via {RECIPE_ID} v{RECIPE_VERSION} at fixed threshold={params.threshold:.2f}.",
        *warning_items,
    ]
    if is_synthetic:
        limitations.insert(0, "Synthetic fixture dataset: values do not reflect original physical experiments.")

    n_val = int(raw["n"])  # type: ignore[call-overload]
    uncertainty = {"sample_size_n": n_val, "method": "fixed_split_point_estimate"}

    metrics: list[dict[str, Any]] = [
        {"metric": "precision", "value": round(float(raw["precision"]), 4), "units": "ratio", "uncertainty": uncertainty, "limitations": limitations},  # type: ignore[arg-type]
        {"metric": "recall", "value": round(float(raw["recall"]), 4), "units": "ratio", "uncertainty": uncertainty, "limitations": limitations},  # type: ignore[arg-type]
        {"metric": "f1", "value": round(float(raw["f1"]), 4), "units": "ratio", "uncertainty": uncertainty, "limitations": limitations},  # type: ignore[arg-type]
        {"metric": "specificity", "value": round(float(raw["specificity"]), 4), "units": "ratio", "uncertainty": uncertainty, "limitations": limitations},  # type: ignore[arg-type]
        {"metric": "sample_count", "value": n_val, "units": "sessions", "uncertainty": None, "limitations": limitations},
    ]

    environment = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": str(np.__version__),
        "pandas": str(pd.__version__),
        "scikit_learn": str(sklearn.__version__),
    }
    return ExecutedExperiment(
        recipe_id=RECIPE_ID,
        recipe_hash=recipe_hash,
        dataset_manifest_hash=dataset_hash,
        params=json.loads(params.model_dump_json()),
        environment=environment,
        metrics=metrics,
        raw_output=raw,
    )
