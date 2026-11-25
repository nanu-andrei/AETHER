"""Deterministic PyMuPDF page-level block extractor and encryption detector."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from aether.domain.errors import ValidationError


@dataclass(frozen=True)
class PyMuPdfPageExtract:
    page_index: int
    blocks: list[dict[str, object]]
    char_count: int
    replacement_char_count: int


def extract_pages_pymupdf(pdf_path: Path, *, max_pages: int = 300) -> tuple[int, list[PyMuPdfPageExtract]]:
    """Inspect physical pages and top-left bounding boxes deterministically using PyMuPDF."""
    with pymupdf.open(pdf_path) as doc:  # type: ignore[no-untyped-call]
        if doc.needs_pass:
            raise ValidationError(
                "Encrypted PDF cannot be processed automatically; supply an authorized readable copy.",
                code="encrypted_pdf",
            )
        page_count = len(doc)
        if page_count == 0:
            raise ValidationError("PDF has zero pages.", code="empty_pdf")
        if page_count > max_pages:
            raise ValidationError(
                f"PDF page count {page_count} exceeds configured limit of {max_pages} pages.",
                code="pdf_page_limit_exceeded",
            )
        pages: list[PyMuPdfPageExtract] = []
        for page_idx, page in enumerate(doc):
            raw_blocks = page.get_text("blocks", sort=True)
            blocks: list[dict[str, object]] = []
            char_count = 0
            replacement_count = 0
            for block_idx, raw in enumerate(raw_blocks):
                x0, y0, x1, y1, text, *_ = raw
                if isinstance(text, str) and text.strip():
                    clean_text = text.strip()
                    char_count += len(clean_text)
                    replacement_count += clean_text.count("\ufffd")
                    blocks.append(
                        {
                            "block_index": block_idx,
                            "page_index": page_idx,
                            "text": clean_text,
                            "bbox": [float(x0), float(y0), float(x1), float(y1)],
                            "coordinate_system": "pdf-top-left",
                        }
                    )
            pages.append(
                PyMuPdfPageExtract(
                    page_index=page_idx,
                    blocks=blocks,
                    char_count=char_count,
                    replacement_char_count=replacement_count,
                )
            )
        return page_count, pages
