"""Deterministic Matplotlib figure generator from registered SQLite experiment metrics (STG-16)."""

from __future__ import annotations

import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from aether.domain.errors import ValidationError  # noqa: E402
from aether.domain.ids import new_uuid, sha256_json, utc_now  # noqa: E402
from aether.domain.schemas import ArtifactRecord, StrictRecord  # noqa: E402
from aether.storage.blobs import put_blob_bytes  # noqa: E402
from aether.storage.repositories import ProjectRepository  # noqa: E402

# Okabe-Ito colorblind-safe palette
_PALETTE = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00")


class GeneratedFigureAsset(StrictRecord):
    png_artifact_id: str
    svg_artifact_id: str
    png_relative_path: str
    svg_relative_path: str
    png_sha256: str
    svg_sha256: str
    title: str
    is_synthetic: bool
    result_ids: tuple[str, ...]
    data_hash: str


def generate_metrics_figure(
    *,
    project_root: Path,
    repo: ProjectRepository,
    result_ids: list[str] | None = None,
    title: str = "Deterministic Experiment Metrics",
) -> GeneratedFigureAsset:
    """Render deterministic SVG + PNG bar chart strictly from persisted SQLite results."""
    all_rows = repo.list_experiment_results(limit=200)
    if result_ids:
        target_set = set(result_ids)
        rows = [r for r in all_rows if str(r["result_id"]) in target_set]
    else:
        rows = all_rows[:12]

    numeric_points: list[tuple[str, float, str, str, bool]] = []
    for r in rows:
        val = json.loads(str(r["value_json"]))
        if not isinstance(val, (int, float)):
            continue
        lims = [str(x).lower() for x in json.loads(str(r["limitations_json"]))]
        syn = any("synthetic" in lim for lim in lims)
        numeric_points.append(
            (str(r["result_id"]), float(val), str(r["metric"]), str(r["units"]), syn)
        )

    if not numeric_points:
        raise ValidationError(
            "No registered numeric experiment results available to plot; never fabricate charts for empty data.",
            code="no_numeric_results_to_plot",
        )

    is_synthetic = any(pt[4] for pt in numeric_points)
    labels = [f"{pt[2]}\n({pt[3]})" for pt in numeric_points]
    values = [pt[1] for pt in numeric_points]
    colors = [_PALETTE[i % len(_PALETTE)] for i in range(len(values))]

    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=150)
    bars = ax.bar(range(len(values)), values, color=colors, edgecolor="#0f172a", linewidth=0.7)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=8.5, rotation=15, ha="right")
    ax.set_ylabel("Measured Value", fontsize=9.5)
    display_title = f"{title} [Synthetic Fixture]" if is_synthetic else title
    ax.set_title(display_title, fontsize=11, pad=10)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bar, val in zip(bars, values, strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height(),
            f"{val:.3g}",
            ha="center",
            va="bottom",
            fontsize=8,
        )
    fig.tight_layout()

    png_buf = io.BytesIO()
    svg_buf = io.BytesIO()
    fig.savefig(png_buf, format="png", bbox_inches="tight")
    fig.savefig(svg_buf, format="svg", bbox_inches="tight")
    plt.close(fig)

    png_bytes = png_buf.getvalue()
    svg_bytes = svg_buf.getvalue()
    blobs_root = project_root / "sources" / "blobs"
    png_sha, _ = put_blob_bytes(blobs_root, png_bytes)
    svg_sha, _ = put_blob_bytes(blobs_root, svg_bytes)
    png_rel = f"sources/blobs/{png_sha[:2]}/{png_sha}"
    svg_rel = f"sources/blobs/{svg_sha[:2]}/{svg_sha}"

    png_id = new_uuid()
    svg_id = new_uuid()
    now = utc_now()
    for art_id, kind, rel, sha, sz in (
        (png_id, "figure_png", png_rel, png_sha, len(png_bytes)),
        (svg_id, "figure_svg", svg_rel, svg_sha, len(svg_bytes)),
    ):
        repo.register_artifact(
            ArtifactRecord(
                artifact_id=art_id,
                kind=kind,
                relative_path=rel,
                sha256=sha,
                bytes=sz,
                schema_version=1,
                producer_stage="STG-16",
                created_at=now,
            )
        )

    used_ids = tuple(pt[0] for pt in numeric_points)
    return GeneratedFigureAsset(
        png_artifact_id=png_id,
        svg_artifact_id=svg_id,
        png_relative_path=png_rel,
        svg_relative_path=svg_rel,
        png_sha256=png_sha,
        svg_sha256=svg_sha,
        title=display_title,
        is_synthetic=is_synthetic,
        result_ids=used_ids,
        data_hash=sha256_json({"result_ids": used_ids, "values": values}),
    )
