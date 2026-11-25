"""Reviewed deterministic analysis recipes."""

from aether.experiments.recipes.binary_detection import BinaryDetectionParams, binary_detection
from aether.experiments.recipes.compare_groups import CompareGroupsParams, compare_groups
from aether.experiments.recipes.descriptive_stats import DescriptiveStatsParams, descriptive_stats
from aether.experiments.recipes.outlier_detection import OutlierDetectionParams, detect_outliers

__all__ = [
    "BinaryDetectionParams",
    "CompareGroupsParams",
    "DescriptiveStatsParams",
    "OutlierDetectionParams",
    "binary_detection",
    "compare_groups",
    "descriptive_stats",
    "detect_outliers",
]
