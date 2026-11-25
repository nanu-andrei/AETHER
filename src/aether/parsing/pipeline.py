"""Unified PDF parsing pipeline validating quality and preserving exact page/block provenance."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from aether.domain.errors import ValidationError
from aether.parsing.docling_adapter import extract_structure_docling
from aether.parsing.pymupdf_adapter import extract_pages_pymupdf, ocr_page_if_available
from aether.parsing.structure import (
    DocumentStructureBundle,
    classify_block_element,
    extract_document_structure,
)

PARSER_VERSION = "aether-parse-1.1"


class ParsedBlock(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    block_id: str
    source_id: str
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    page_index: int = Field(ge=0)
    printed_page: str | None = None
    section_path: tuple[str, ...] = ()
    text: str = Field(min_length=1)
    bbox: tuple[float, float, float, float] | None = None
    coordinate_system: Literal["pdf-top-left", "docling-bottom-left"] = "pdf-top-left"
    page_quality: Literal["good", "suspect", "failed", "not_text_expected"] = "good"
    parser_engine: Literal["docling", "pymupdf"] = "pymupdf"
    element_kind: Literal["prose", "table", "equation", "figure_caption", "reference", "heading"] = "prose"


@dataclass(frozen=True)
class ParsedDocument:
    source_id: str
    source_hash: str
    parser_version: str
    page_count: int
    overall_quality: Literal["good", "suspect", "failed"]
    blocks: list[ParsedBlock]
    page_summaries: list[dict[str, Any]]
    warnings: list[str]
    structure: DocumentStructureBundle | None = None
    suspect_page_indices: tuple[int, ...] = ()
    requires_quality_approval: bool = False
    ocr_pages_attempted: tuple[int, ...] = ()

    def to_artifact_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_hash": self.source_hash,
            "parser_version": self.parser_version,
            "page_count": self.page_count,
            "overall_quality": self.overall_quality,
            "requires_quality_approval": self.requires_quality_approval,
            "suspect_page_indices": list(self.suspect_page_indices),
            "ocr_pages_attempted": list(self.ocr_pages_attempted),
            "warnings": self.warnings,
            "page_summaries": self.page_summaries,
            "blocks": [b.model_dump(mode="json") for b in self.blocks],
            "structure": self.structure.model_dump(mode="json") if self.structure is not None else None,
        }


def _make_block_id(source_hash: str, page_index: int, seq: int) -> str:
    return str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"aether:block:{source_hash}:{PARSER_VERSION}:{page_index}:{seq}")
    )


def parse_pdf_source(
    *,
    pdf_path: Path,
    source_id: str,
    source_hash: str,
    max_pages: int = 300,
    use_docling: bool = False,
) -> ParsedDocument:
    """Validate PDF signature, run PyMuPDF baseline + optional Docling structure, and assess quality."""
    header = pdf_path.read_bytes()[:1024]
    if b"%PDF-" not in header:
        raise ValidationError("Source file is not a valid PDF (%PDF- header missing)", code="invalid_pdf")

    page_count, pymupdf_pages = extract_pages_pymupdf(pdf_path, max_pages=max_pages)
    warnings: list[str] = []

    docling_by_page: dict[int, list[dict[str, Any]]] = {}
    if use_docling:
        try:
            _, docling_items = extract_structure_docling(pdf_path)
            for item in docling_items:
                provs = item.get("provenance") or []
                page_idx = int(provs[0]["page_index"]) if provs else 0
                docling_by_page.setdefault(page_idx, []).append(item)
        except Exception as exc:
            warnings.append(f"Docling conversion unavailable ({type(exc).__name__}); using PyMuPDF page fallback.")

    blocks: list[ParsedBlock] = []
    page_summaries: list[dict[str, Any]] = []
    pymupdf_tables: dict[int, list[dict[str, Any]]] = {}
    suspect_page_indices: list[int] = []
    ocr_pages_attempted: list[int] = []
    good_pages = 0
    suspect_pages = 0
    section_heading: tuple[str, ...] = ("Document",)

    for page in pymupdf_pages:
        if page.tables:
            pymupdf_tables[page.page_index] = page.tables
        garbled_ratio = (
            page.replacement_char_count / page.char_count if page.char_count > 0 else 0.0
        )
        raw_page_blocks = list(page.blocks)
        if page.char_count == 0 or (page.image_count > 0 and page.char_count < 20):
            ocr_pages_attempted.append(page.page_index)
            ocr_text = ocr_page_if_available(pdf_path, page.page_index)
            if ocr_text:
                raw_page_blocks = [
                    {
                        "block_index": 0,
                        "page_index": page.page_index,
                        "text": ocr_text,
                        "bbox": None,
                        "coordinate_system": "pdf-top-left",
                    }
                ]
                quality: Literal["good", "suspect", "failed", "not_text_expected"] = "suspect"
                suspect_pages += 1
                suspect_page_indices.append(page.page_index)
                warnings.append(
                    f"Page {page.page_index + 1} recovered via bounded local OCR; human quality inspection recommended."
                )
            else:
                quality = "suspect"
                suspect_pages += 1
                suspect_page_indices.append(page.page_index)
                warnings.append(
                    f"Page {page.page_index + 1} extracted insufficient text (scanned/image page and local OCR unavailable)."
                )
        elif garbled_ratio > 0.05:
            quality = "suspect"
            suspect_pages += 1
            suspect_page_indices.append(page.page_index)
            warnings.append(f"Page {page.page_index + 1} has high replacement-character ratio ({garbled_ratio:.2%}).")
        else:
            quality = "good"
            good_pages += 1

        if section_heading == ("Document",) and page.page_index == 0:
            section_heading = ("Page 1",)
        seq = 0
        for raw_block in raw_page_blocks:
            text = str(raw_block["text"])
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            first_line = lines[0] if lines else text
            if first_line.startswith("Section ") or first_line.lower() in {"abstract", "introduction", "methods", "results", "discussion", "limitations", "conclusion", "references", "bibliography"}:
                section_heading = (first_line,)
            elem_kind = classify_block_element(text, section_heading)
            bbox_raw = raw_block["bbox"]
            bbox_tuple: tuple[float, float, float, float] | None = None
            if isinstance(bbox_raw, list) and len(bbox_raw) == 4:
                bbox_tuple = (
                    float(bbox_raw[0]),
                    float(bbox_raw[1]),
                    float(bbox_raw[2]),
                    float(bbox_raw[3]),
                )
            blocks.append(
                ParsedBlock(
                    block_id=_make_block_id(source_hash, page.page_index, seq),
                    source_id=source_id,
                    source_hash=source_hash,
                    page_index=page.page_index,
                    printed_page=str(page.page_index + 1),
                    section_path=section_heading,
                    text=text,
                    bbox=bbox_tuple,
                    coordinate_system="pdf-top-left",
                    page_quality=quality,
                    parser_engine="docling" if page.page_index in docling_by_page else "pymupdf",
                    element_kind=elem_kind,  # type: ignore[arg-type]
                )
            )
            seq += 1

        page_summaries.append(
            {
                "page_index": page.page_index,
                "char_count": page.char_count,
                "image_count": page.image_count,
                "table_count": len(page.tables),
                "quality": quality,
                "block_count": seq,
                "docling_items": len(docling_by_page.get(page.page_index, [])),
            }
        )

    if not blocks:
        overall_quality: Literal["good", "suspect", "failed"] = "failed"
    elif suspect_pages > 0 or good_pages < page_count:
        overall_quality = "suspect"
    else:
        overall_quality = "good"

    requires_quality_approval = overall_quality == "failed" or (
        page_count > 0 and (len(suspect_page_indices) / page_count) > 0.20
    )
    structure = extract_document_structure(
        source_hash=source_hash,
        blocks=blocks,
        pymupdf_tables=pymupdf_tables,
    )

    return ParsedDocument(
        source_id=source_id,
        source_hash=source_hash,
        parser_version=PARSER_VERSION,
        page_count=page_count,
        overall_quality=overall_quality,
        blocks=blocks,
        page_summaries=page_summaries,
        warnings=warnings,
        structure=structure,
        suspect_page_indices=tuple(suspect_page_indices),
        requires_quality_approval=requires_quality_approval,
        ocr_pages_attempted=tuple(ocr_pages_attempted),
    )
