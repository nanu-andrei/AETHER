"""Reviewed deterministic Tukey IQR & MAD outlier detection recipe."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

RECIPE_ID = "outlier_iqr_v1"
RECIPE_VERSION = "1.0.0"


class OutlierDetectionParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value_col: str = Field(default="csi_variance_score", min_length=1, max_length=128)
    iqr_multiplier: float = Field(default=1.5, gt=0.0, le=5.0)
    units: str = Field(default="unitless", min_length=1, max_length=64)


def detect_outliers(
    df: pd.DataFrame,
    *,
    value_col: str,
    iqr_multiplier: float = 1.5,
) -> dict[str, Any]:
    """Identify numeric outliers strictly using deterministic Tukey IQR fences and MAD scale."""
    if value_col not in df.columns:
        raise ValueError(f"Missing column '{value_col}' in dataset")
    if df.empty:
        raise ValueError("Empty dataset; cannot run outlier detection")

    series = pd.to_numeric(df[value_col], errors="raise")
    vals = series.to_numpy(dtype=float)
    if not np.isfinite(vals).all():
        raise ValueError("Dataset contains NaN or non-finite values")
    n = int(len(vals))
    if n < 4:
        raise ValueError("Outlier IQR detection requires at least 4 observations")

    q1, med, q3 = [float(x) for x in np.percentile(vals, [25.0, 50.0, 75.0])]
    iqr = q3 - q1
    lower_fence = q1 - iqr_multiplier * iqr
    upper_fence = q3 + iqr_multiplier * iqr
    outlier_mask = (vals < lower_fence) | (vals > upper_fence)
    outlier_indices = [int(i) for i in np.where(outlier_mask)[0]]
    mad = float(np.median(np.abs(vals - med)))

    warnings: list[str] = []
    if iqr == 0.0:
        warnings.append("Zero IQR encountered; fence matches quartile bounds.")

    return {
        "n": n,
        "outlier_count": len(outlier_indices),
        "outlier_fraction": float(len(outlier_indices) / n),
        "outlier_indices": outlier_indices[:50],
        "q1": q1,
        "median": med,
        "q3": q3,
        "iqr": iqr,
        "mad": mad,
        "lower_fence": float(lower_fence),
        "upper_fence": float(upper_fence),
        "warnings": warnings,
    }
