"""Structured manuscript AST schema and deterministic AST-to-Markdown/LaTeX renderers."""

from aether.manuscript.renderer import render_section_markdown
from aether.manuscript.schema import (
    CitationRun,
    Heading,
    Paragraph,
    ResultRun,
    SectionBlock,
    SectionDocument,
    TextRun,
)

__all__ = [
    "CitationRun",
    "Heading",
    "Paragraph",
    "ResultRun",
    "SectionBlock",
    "SectionDocument",
    "TextRun",
    "render_section_markdown",
]
