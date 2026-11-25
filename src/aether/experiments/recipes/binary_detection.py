"""Deterministic binary detection classification metrics recipe (no dynamic code execution)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

RECIPE_ID = "binary_detection_v1"
RECIPE_VERSION = "1.0.0"


class BinaryDetectionParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    threshold: float = Field(default=0.5, ge=-1e6, le=1e6)
    label_col: str = Field(default="occupancy_label", min_length=1, max_length=64)
    score_col: str = Field(default="csi_variance_score", min_length=1, max_length=64)


def binary_detection(
    df: pd.DataFrame,
    *,
    threshold: float,
    label_col: str,
    score_col: str,
) -> dict[str, object]:
    """Compute exact binary confusion matrix and classification metrics without NaN suppression."""
    required = [label_col, score_col]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")
    if df.empty or df[required].isna().any().any():
        raise ValueError("Missing or empty evaluation data; explicit handling required")

    y = pd.to_numeric(df[label_col], errors="raise").to_numpy()
    x = pd.to_numeric(df[score_col], errors="raise").to_numpy(dtype=float)
    if not np.isin(y, [0, 1]).all() or not np.isfinite(x).all():
        raise ValueError("Invalid label (must be 0/1) or non-finite score values")
    if len(np.unique(y)) != 2:
        raise ValueError("Both positive (1) and negative (0) classes are required")

    pred = (x >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y.astype(int), pred, labels=[0, 1]).ravel()
    specificity = float(tn / (tn + fp)) if (tn + fp) > 0 else 0.0
    warnings: list[str] = []
    if tp + fp == 0:
        warnings.append("Precision set to 0.0 by zero-division policy when no positives predicted")
    if tn + fp == 0:
        warnings.append("Specificity set to 0.0 when negative class is absent")

    return {
        "n": int(len(y)),
        "threshold": float(threshold),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "precision": float(precision_score(y.astype(int), pred, zero_division=0)),
        "recall": float(recall_score(y.astype(int), pred, zero_division=0)),
        "f1": float(f1_score(y.astype(int), pred, zero_division=0)),
        "specificity": specificity,
        "warnings": warnings,
    }
