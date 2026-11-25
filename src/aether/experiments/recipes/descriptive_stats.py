"""Reviewed deterministic descriptive statistics + 95% confidence interval recipe."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from scipy import stats

RECIPE_ID = "descriptive_stats_v1"
RECIPE_VERSION = "1.0.0"


class DescriptiveStatsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value_col: str = Field(default="csi_variance_score", min_length=1, max_length=128)
    units: str = Field(default="unitless", min_length=1, max_length=64)
    confidence_level: float = Field(default=0.95, gt=0.5, lt=0.999)


def descriptive_stats(
    df: pd.DataFrame,
    *,
    value_col: str,
    confidence_level: float = 0.95,
) -> dict[str, Any]:
    """Compute exact descriptive summary + t-interval over finite numeric values."""
    if value_col not in df.columns:
        raise ValueError(f"Missing column '{value_col}' in dataset")
    if df.empty:
        raise ValueError("Empty dataset; cannot compute statistics")

    raw_series = pd.to_numeric(df[value_col], errors="coerce")
    missing_count = int(raw_series.isna().sum())
    clean = raw_series.dropna().to_numpy(dtype=float)
    clean = clean[np.isfinite(clean)]
    n = int(len(clean))
    if n < 2:
        raise ValueError("At least 2 finite numeric observations are required")

    mean = float(np.mean(clean))
    std = float(np.std(clean, ddof=1))
    median = float(np.median(clean))
    q25, q75 = np.percentile(clean, [25.0, 75.0])
    iqr = float(q75 - q25)
    se = std / float(np.sqrt(n))
    alpha = 1.0 - confidence_level
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1))
    ci_low = mean - t_crit * se
    ci_high = mean + t_crit * se

    warnings: list[str] = []
    if missing_count > 0:
        warnings.append(f"Excluded {missing_count} non-finite/missing values prior to calculation.")
    if n < 30:
        warnings.append("Small sample size (n < 30): t-interval assumes approximate normality.")

    return {
        "n": n,
        "missing_count": missing_count,
        "mean": mean,
        "std": std,
        "median": median,
        "iqr": iqr,
        "min": float(np.min(clean)),
        "max": float(np.max(clean)),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "confidence_level": confidence_level,
        "warnings": warnings,
    }
