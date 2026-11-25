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

from aether.domain.errors import ValidationError
from aether.domain.ids import sha256_bytes
from aether.experiments.recipes.binary_detection import (
    RECIPE_ID,
    RECIPE_VERSION,
    BinaryDetectionParams,
    binary_detection,
)
from aether.experiments.recipes.compare_groups import (
    RECIPE_ID as COMPARE_RECIPE_ID,
)
from aether.experiments.recipes.compare_groups import (
    RECIPE_VERSION as COMPARE_RECIPE_VERSION,
)
from aether.experiments.recipes.compare_groups import (
    CompareGroupsParams,
    compare_groups,
)
from aether.experiments.recipes.descriptive_stats import (
    RECIPE_ID as DESC_RECIPE_ID,
)
from aether.experiments.recipes.descriptive_stats import (
    RECIPE_VERSION as DESC_RECIPE_VERSION,
)
from aether.experiments.recipes.descriptive_stats import (
    DescriptiveStatsParams,
    descriptive_stats,
)
from aether.experiments.recipes.outlier_detection import (
    RECIPE_ID as OUTLIER_RECIPE_ID,
)
from aether.experiments.recipes.outlier_detection import (
    RECIPE_VERSION as OUTLIER_RECIPE_VERSION,
)
from aether.experiments.recipes.outlier_detection import (
    OutlierDetectionParams,
    detect_outliers,
)
from aether.storage.paths import safe_resolve_under

WHITELISTED_RECIPES: tuple[str, ...] = (
    RECIPE_ID,
    DESC_RECIPE_ID,
    OUTLIER_RECIPE_ID,
    COMPARE_RECIPE_ID,
)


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


def _extract_warnings(raw: dict[str, Any]) -> list[str]:
    val = raw.get("warnings")
    return [str(w) for w in val] if isinstance(val, list) else []


def run_whitelisted_recipe(
    *,
    recipe_id: str,
    project_root: Path,
    relative_csv_path: str,
    params_dict: dict[str, Any] | None = None,
    is_synthetic: bool = False,
) -> ExecutedExperiment:
    """Execute one reviewed, whitelisted deterministic recipe by ID without dynamic code execution."""
    raw_params = dict(params_dict or {})
    if recipe_id == RECIPE_ID:
        return run_binary_detection_csv(
            project_root=project_root,
            relative_csv_path=relative_csv_path,
            params=BinaryDetectionParams.model_validate(raw_params),
            is_synthetic=is_synthetic,
        )

    csv_path = safe_resolve_under(project_root, relative_csv_path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {relative_csv_path}")
    csv_bytes = csv_path.read_bytes()
    dataset_hash = sha256_bytes(csv_bytes)
    df = pd.read_csv(csv_path)
    environment = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": str(np.__version__),
        "pandas": str(pd.__version__),
        "scikit_learn": str(sklearn.__version__),
    }

    if recipe_id == DESC_RECIPE_ID:
        p_desc = DescriptiveStatsParams.model_validate(raw_params)
        recipe_src = inspect.getsource(descriptive_stats).encode("utf-8")
        recipe_hash = sha256_bytes(f"{DESC_RECIPE_ID}:{DESC_RECIPE_VERSION}:".encode() + recipe_src)
        raw = descriptive_stats(df, value_col=p_desc.value_col, confidence_level=p_desc.confidence_level)
        lim = [
            f"Computed deterministically via {DESC_RECIPE_ID} v{DESC_RECIPE_VERSION} on '{p_desc.value_col}'.",
            *_extract_warnings(raw),
        ]
        if is_synthetic:
            lim.insert(0, "Synthetic fixture dataset: values do not reflect original physical experiments.")
        unc = {"sample_size_n": int(raw["n"]), "ci_95_low": round(float(raw["ci_low"]), 4), "ci_95_high": round(float(raw["ci_high"]), 4)}
        metrics = [
            {"metric": "mean", "value": round(float(raw["mean"]), 4), "units": p_desc.units, "uncertainty": unc, "limitations": lim},
            {"metric": "std", "value": round(float(raw["std"]), 4), "units": p_desc.units, "uncertainty": unc, "limitations": lim},
            {"metric": "median", "value": round(float(raw["median"]), 4), "units": p_desc.units, "uncertainty": None, "limitations": lim},
            {"metric": "iqr", "value": round(float(raw["iqr"]), 4), "units": p_desc.units, "uncertainty": None, "limitations": lim},
        ]
        return ExecutedExperiment(
            recipe_id=DESC_RECIPE_ID,
            recipe_hash=recipe_hash,
            dataset_manifest_hash=dataset_hash,
            params=json.loads(p_desc.model_dump_json()),
            environment=environment,
            metrics=metrics,
            raw_output=raw,
        )

    if recipe_id == OUTLIER_RECIPE_ID:
        p_out = OutlierDetectionParams.model_validate(raw_params)
        recipe_src = inspect.getsource(detect_outliers).encode("utf-8")
        recipe_hash = sha256_bytes(f"{OUTLIER_RECIPE_ID}:{OUTLIER_RECIPE_VERSION}:".encode() + recipe_src)
        raw = detect_outliers(df, value_col=p_out.value_col, iqr_multiplier=p_out.iqr_multiplier)
        lim = [
            f"Computed deterministically via {OUTLIER_RECIPE_ID} v{OUTLIER_RECIPE_VERSION} (k={p_out.iqr_multiplier}).",
            *_extract_warnings(raw),
        ]
        if is_synthetic:
            lim.insert(0, "Synthetic fixture dataset: values do not reflect original physical experiments.")
        metrics = [
            {"metric": "outlier_count", "value": int(raw["outlier_count"]), "units": "rows", "uncertainty": {"lower_fence": raw["lower_fence"], "upper_fence": raw["upper_fence"]}, "limitations": lim},
            {"metric": "outlier_fraction", "value": round(float(raw["outlier_fraction"]), 4), "units": "ratio", "uncertainty": None, "limitations": lim},
            {"metric": "mad", "value": round(float(raw["mad"]), 4), "units": p_out.units, "uncertainty": None, "limitations": lim},
        ]
        return ExecutedExperiment(
            recipe_id=OUTLIER_RECIPE_ID,
            recipe_hash=recipe_hash,
            dataset_manifest_hash=dataset_hash,
            params=json.loads(p_out.model_dump_json()),
            environment=environment,
            metrics=metrics,
            raw_output=raw,
        )

    if recipe_id == COMPARE_RECIPE_ID:
        p_cmp = CompareGroupsParams.model_validate(raw_params)
        recipe_src = inspect.getsource(compare_groups).encode("utf-8")
        recipe_hash = sha256_bytes(f"{COMPARE_RECIPE_ID}:{COMPARE_RECIPE_VERSION}:".encode() + recipe_src)
        raw = compare_groups(
            df,
            group_col=p_cmp.group_col,
            value_col=p_cmp.value_col,
            session_col=p_cmp.session_col,
        )
        lim = [
            f"Welch comparison via {COMPARE_RECIPE_ID} v{COMPARE_RECIPE_VERSION} ({raw['group_a']} vs {raw['group_b']}).",
            *_extract_warnings(raw),
        ]
        if is_synthetic:
            lim.insert(0, "Synthetic fixture dataset: values do not reflect original physical experiments.")
        unc = {"n_a": int(raw["n_a"]), "n_b": int(raw["n_b"]), "welch_t": round(float(raw["welch_t_statistic"]), 4)}
        metrics = [
            {"metric": "mean_difference", "value": round(float(raw["mean_difference"]), 4), "units": p_cmp.units, "uncertainty": unc, "limitations": lim},
            {"metric": "cohens_d", "value": round(float(raw["cohens_d"]), 4), "units": "sd_units", "uncertainty": unc, "limitations": lim},
            {"metric": "welch_p_value", "value": round(float(raw["p_value"]), 6), "units": "probability", "uncertainty": unc, "limitations": lim},
        ]
        return ExecutedExperiment(
            recipe_id=COMPARE_RECIPE_ID,
            recipe_hash=recipe_hash,
            dataset_manifest_hash=dataset_hash,
            params=json.loads(p_cmp.model_dump_json()),
            environment=environment,
            metrics=metrics,
            raw_output=raw,
        )

    raise ValidationError(
        f"Unsupported or unreviewed analysis recipe '{recipe_id}'. Allowed: {WHITELISTED_RECIPES}",
        code="unsupported_analysis_recipe",
    )
