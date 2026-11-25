"""Deterministic, reviewed analysis recipes for reproducible numerical evaluation."""

from aether.experiments.recipes.binary_detection import BinaryDetectionParams, binary_detection
from aether.experiments.runner import run_binary_detection_csv

__all__ = [
    "BinaryDetectionParams",
    "binary_detection",
    "run_binary_detection_csv",
]
