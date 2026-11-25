"""Offline-configured Docling PDF document conversion adapter."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption


def create_offline_converter(*, document_timeout: float = 45.0) -> DocumentConverter:
    """Create a local-only Docling DocumentConverter with remote services disabled."""
    opts = PdfPipelineOptions(
        do_ocr=False,
        do_table_structure=False,
        do_picture_classification=False,
        do_picture_description=False,
        do_chart_extraction=False,
        do_code_enrichment=False,
        do_formula_enrichment=False,
        enable_remote_services=False,
        allow_external_plugins=False,
        document_timeout=document_timeout,
    )
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


def extract_structure_docling(
    pdf_path: Path,
    *,
    converter: DocumentConverter | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run Docling extraction and return raw export dict + normalized item blocks."""
    conv = converter or create_offline_converter()
    converted = conv.convert(pdf_path)
    if converted.status not in {ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS}:
        raise RuntimeError(f"Docling conversion returned status {converted.status}")

    doc = converted.document
    blocks: list[dict[str, Any]] = []
    for idx, (item, level) in enumerate(doc.iterate_items()):
        text = getattr(item, "text", None)
        if not isinstance(text, str) or not text.strip():
            continue
        provenance: list[dict[str, Any]] = []
        for prov in getattr(item, "prov", []) or []:
            bbox_obj = getattr(prov, "bbox", None)
            bbox_list: list[float] | None = None
            if bbox_obj is not None:
                bbox_list = [
                    float(getattr(bbox_obj, "l", 0.0)),
                    float(getattr(bbox_obj, "t", 0.0)),
                    float(getattr(bbox_obj, "r", 0.0)),
                    float(getattr(bbox_obj, "b", 0.0)),
                ]
            provenance.append(
                {
                    "page_index": int(prov.page_no) - 1,
                    "bbox": bbox_list,
                    "charspan": list(prov.charspan) if getattr(prov, "charspan", None) else None,
                    "coordinate_system": "docling-bottom-left",
                }
            )
        blocks.append(
            {
                "item_index": idx,
                "label": str(getattr(item, "label", "text")),
                "level": int(level),
                "text": text.strip(),
                "provenance": provenance,
            }
        )
    return doc.export_to_dict(), blocks
