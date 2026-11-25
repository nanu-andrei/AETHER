"""Reviewed deterministic two-group comparison recipe with Welch t-test and session-leakage check."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from scipy import stats

RECIPE_ID = "compare_groups_v1"
RECIPE_VERSION = "1.0.0"


class CompareGroupsParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_col: str = Field(default="occupancy_label", min_length=1, max_length=128)
    value_col: str = Field(default="csi_variance_score", min_length=1, max_length=128)
    session_col: str | None = Field(default=None, max_length=128)
    units: str = Field(default="unitless", min_length=1, max_length=64)


def compare_groups(
    df: pd.DataFrame,
    *,
    group_col: str,
    value_col: str,
    session_col: str | None = None,
) -> dict[str, Any]:
    """Compare exactly two labeled groups with Welch t-test, Cohen's d, and optional session leakage check."""
    required = [group_col, value_col]
    if session_col:
        required.append(session_col)
    if any(c not in df.columns for c in required):
        raise ValueError("Missing required comparison columns in dataset")
    if df[[group_col, value_col]].isna().any().any() or df.empty:
        raise ValueError("Missing or empty data in comparison columns")

    groups = list(pd.unique(df[group_col]))
    if len(groups) != 2:
        raise ValueError(f"Group comparison requires exactly 2 distinct groups; found {len(groups)}")

    g0, g1 = sorted(groups, key=lambda x: str(x))
    x0 = pd.to_numeric(df.loc[df[group_col] == g0, value_col], errors="raise").to_numpy(dtype=float)
    x1 = pd.to_numeric(df.loc[df[group_col] == g1, value_col], errors="raise").to_numpy(dtype=float)
    if not (np.isfinite(x0).all() and np.isfinite(x1).all()):
        raise ValueError("Non-finite numeric values encountered")
    if len(x0) < 2 or len(x1) < 2:
        raise ValueError("Each group must contain at least 2 observations")

    m0, m1 = float(np.mean(x0)), float(np.mean(x1))
    s0, s1 = float(np.std(x0, ddof=1)), float(np.std(x1, ddof=1))
    mean_diff = m1 - m0
    pooled_var = (((len(x0) - 1) * (s0**2)) + ((len(x1) - 1) * (s1**2))) / (len(x0) + len(x1) - 2)
    cohens_d = mean_diff / float(np.sqrt(pooled_var)) if pooled_var > 0 else 0.0

    t_res = stats.ttest_ind(x1, x0, equal_var=False)
    t_stat = float(t_res.statistic)
    p_val = float(t_res.pvalue)

    warnings: list[str] = []
    leakage_detected = False
    if session_col:
        s_g0 = set(df.loc[df[group_col] == g0, session_col].astype(str))
        s_g1 = set(df.loc[df[group_col] == g1, session_col].astype(str))
        overlap = s_g0 & s_g1
        if overlap:
            leakage_detected = True
            warnings.append(
                f"Session/group leakage detected across {len(overlap)} shared '{session_col}' identifiers; "
                "treat p-value as paired/correlated rather than independent!"
            )

    return {
        "n_total": int(len(x0) + len(x1)),
        "group_a": str(g0),
        "group_b": str(g1),
        "n_a": int(len(x0)),
        "n_b": int(len(x1)),
        "mean_a": m0,
        "mean_b": m1,
        "mean_difference": float(mean_diff),
        "cohens_d": float(cohens_d),
        "welch_t_statistic": t_stat,
        "p_value": p_val,
        "session_leakage_detected": leakage_detected,
        "warnings": warnings,
    }
