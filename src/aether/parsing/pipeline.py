"""Unified PDF parsing pipeline validating quality and preserving exact page/block provenance."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from aether.domain.errors import ValidationError
from aether.parsing.docling_adapter import extract_structure_docling
from aether.parsing.pymupdf_adapter import extract_pages_pymupdf

PARSER_VERSION = "aether-parse-1.0"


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

    def to_artifact_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_hash": self.source_hash,
            "parser_version": self.parser_version,
            "page_count": self.page_count,
            "overall_quality": self.overall_quality,
            "warnings": self.warnings,
            "page_summaries": self.page_summaries,
            "blocks": [b.model_dump(mode="json") for b in self.blocks],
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
    good_pages = 0
    suspect_pages = 0

    for page in pymupdf_pages:
        garbled_ratio = (
            page.replacement_char_count / page.char_count if page.char_count > 0 else 0.0
        )
        if page.char_count == 0:
            quality: Literal["good", "suspect", "failed", "not_text_expected"] = "suspect"
            suspect_pages += 1
            warnings.append(f"Page {page.page_index + 1} extracted zero text characters.")
        elif garbled_ratio > 0.05:
            quality = "suspect"
            suspect_pages += 1
            warnings.append(f"Page {page.page_index + 1} has high replacement-character ratio ({garbled_ratio:.2%}).")
        else:
            quality = "good"
            good_pages += 1

        # Prefer PyMuPDF line/paragraph blocks mapped with top-left coordinates; incorporate section hints from headings.
        section_heading: tuple[str, ...] = (f"Page {page.page_index + 1}",)
        seq = 0
        for raw_block in page.blocks:
            text = str(raw_block["text"])
            # Split multi-line paragraphs when explicit Section header line leads the block
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            first_line = lines[0] if lines else text
            if first_line.startswith("Section "):
                section_heading = (first_line,)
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
                )
            )
            seq += 1

        page_summaries.append(
            {
                "page_index": page.page_index,
                "char_count": page.char_count,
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

    return ParsedDocument(
        source_id=source_id,
        source_hash=source_hash,
        parser_version=PARSER_VERSION,
        page_count=page_count,
        overall_quality=overall_quality,
        blocks=blocks,
        page_summaries=page_summaries,
        warnings=warnings,
    )
