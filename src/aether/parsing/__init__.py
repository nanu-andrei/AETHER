"""Scientific PDF parsing, layout extraction, and page provenance verification."""

from aether.parsing.pipeline import ParsedBlock, ParsedDocument, parse_pdf_source

__all__ = ["ParsedBlock", "ParsedDocument", "parse_pdf_source"]
