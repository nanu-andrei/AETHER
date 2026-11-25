"""Deterministic sample-research PDF and synthetic CSV fixtures (explicitly labeled synthetic)."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass

import pymupdf

SAMPLE_LABEL = "Sample workspace · synthetic research"


@dataclass(frozen=True)
class SampleFixtureBundle:
    label: str
    pdf_filename: str
    pdf_bytes: bytes
    csv_filename: str
    csv_bytes: bytes
    metadata_json: str


def build_synthetic_pdf_bytes() -> bytes:
    """Render a clean two-page licensed synthetic PDF covering Wi-Fi CSI presence detection."""
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    page1 = doc.new_page(width=612, height=792)
    page1_text = (
        "Synthetic Benchmark Study: Device-Free Wi-Fi CSI Presence Sensing\n\n"
        "Section 1: Experimental Protocol and Amplitude Stability\n\n"
        "Controlled residential channel state information measurements collected across "
        "120 balanced empty and occupied sessions demonstrated that normalized subcarrier variance "
        "reliably separates human presence from background RF drift when operating in static environments. "
        "In our synthetic calibration cohort at 5.2 GHz, threshold calibration achieved precision above 0.90 "
        "under single-antenna line-of-sight geometry.\n"
    )
    page1.insert_textbox(pymupdf.Rect(56, 56, 556, 736), page1_text, fontsize=11)  # type: ignore[no-untyped-call]

    page2 = doc.new_page(width=612, height=792)
    page2_text = (
        "Section 2: Limitations and Contradictory Indoor Multipath Findings\n\n"
        "Contrary to idealized static claims, transient metallic door motion and nearby AP roaming "
        "introduced false-positive occupancy spikes in 14 percent of unattended corridor traces. "
        "Therefore stationary presence detection requires explicit session-level calibration rather "
        "than assuming universal threshold invariance across distinct building topologies.\n"
    )
    page2.insert_textbox(pymupdf.Rect(56, 56, 556, 736), page2_text, fontsize=11)  # type: ignore[no-untyped-call]

    out = doc.tobytes()  # type: ignore[no-untyped-call]
    doc.close()  # type: ignore[no-untyped-call]
    return bytes(out)


def build_synthetic_csv_bytes() -> bytes:
    """Create a deterministic labeled occupancy dataset for the binary_detection recipe."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["session_id", "occupancy_label", "csi_variance_score"])
    rows = [
        ("s-01", 0, 0.12),
        ("s-02", 0, 0.19),
        ("s-03", 0, 0.28),
        ("s-04", 0, 0.34),
        ("s-05", 0, 0.41),
        ("s-06", 0, 0.56),  # 1 false positive at threshold=0.50
        ("s-07", 1, 0.44),  # 1 false negative at threshold=0.50
        ("s-08", 1, 0.62),
        ("s-09", 1, 0.71),
        ("s-10", 1, 0.79),
        ("s-11", 1, 0.85),
        ("s-12", 1, 0.93),
    ]
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def generate_sample_fixture_bundle() -> SampleFixtureBundle:
    """Generate the complete explicitly-labeled synthetic vertical-slice fixture bundle."""
    metadata = {
        "label": SAMPLE_LABEL,
        "is_synthetic": True,
        "license": "CC0-1.0-synthetic-test-fixture",
        "origin": "local://aether/fixtures/synthetic_wifi_csi_v1",
        "notice": (
            "Synthetic fixture bundle for offline/smoke verification only; "
            "results are labeled synthetic and do not represent original human research."
        ),
        "expected_binary_detection_params": {
            "threshold": 0.50,
            "label_col": "occupancy_label",
            "score_col": "csi_variance_score",
        },
    }
    return SampleFixtureBundle(
        label=SAMPLE_LABEL,
        pdf_filename="synthetic_wifi_csi_paper.pdf",
        pdf_bytes=build_synthetic_pdf_bytes(),
        csv_filename="synthetic_occupancy_sessions.csv",
        csv_bytes=build_synthetic_csv_bytes(),
        metadata_json=json.dumps(metadata, indent=2),
    )
