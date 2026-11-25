"""Strict Pydantic AST schema for structured manuscript sections (Ch. 19.2)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class TextRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["text"] = "text"
    text: str


class CitationRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["citation"] = "citation"
    evidence_ids: list[str] = Field(min_length=1)


class ResultRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["result"] = "result"
    result_id: str
    format: Literal["integer", "decimal_2", "percent_1"]


InlineRun = Annotated[TextRun | CitationRun | ResultRun, Field(discriminator="kind")]


class Heading(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_id: str
    kind: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=4)
    text: str = Field(min_length=1)


class Paragraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    block_id: str
    kind: Literal["paragraph"] = "paragraph"
    runs: list[InlineRun] = Field(min_length=1)
    claim_ids: list[str] = Field(default_factory=list)


SectionBlock = Annotated[Heading | Paragraph, Field(discriminator="kind")]


class SectionDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str
    section_kind: str
    title: str
    is_synthetic: bool = False
    blocks: list[SectionBlock] = Field(min_length=1)
