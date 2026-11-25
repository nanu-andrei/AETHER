"""Unit tests for M1 deterministic parsing, chunking, span validation, experiments, gateway, and AST."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pymupdf
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict

from aether.agents.factory import build_scoped_stage_agent
from aether.agents.guard import ToolContext
from aether.config import Settings
from aether.domain.errors import (
    ExternalInferenceDisabledError,
    QuotaExhaustedError,
    ValidationError,
)
from aether.domain.ids import new_uuid, sha256_bytes
from aether.domain.schemas import EvidenceCandidate
from aether.evidence.spans import validate_span
from aether.experiments.recipes.binary_detection import BinaryDetectionParams, binary_detection
from aether.experiments.runner import run_binary_detection_csv
from aether.llm.gateway import ModelGateway
from aether.manuscript.renderer import render_section_markdown
from aether.manuscript.schema import CitationRun, Paragraph, ResultRun, SectionDocument, TextRun
from aether.parsing.pipeline import parse_pdf_source
from aether.retrieval.chunker import chunk_parsed_document
from aether.services.sample_fixture import generate_sample_fixture_bundle
from aether.storage.paths import ensure_project_tree
from aether.storage.repositories import ProjectRepository
from aether.workflow.registry import STAGES_BY_ID


def test_binary_detection_recipe_exact_metrics_and_guards(tmp_path: Path) -> None:
    bundle = generate_sample_fixture_bundle()
    proj = tmp_path / "proj"
    ensure_project_tree(proj)
    csv_path = proj / "original_work" / bundle.csv_filename
    csv_path.write_bytes(bundle.csv_bytes)

    executed = run_binary_detection_csv(
        project_root=proj,
        relative_csv_path=f"original_work/{bundle.csv_filename}",
        params=BinaryDetectionParams(threshold=0.50),
        is_synthetic=True,
    )
    # 12 rows: tn=5, fp=1, fn=1, tp=5 -> precision=5/6, recall=5/6, f1=5/6
    assert executed.raw_output["tp"] == 5
    assert executed.raw_output["fp"] == 1
    assert executed.raw_output["fn"] == 1
    assert executed.raw_output["tn"] == 5
    metrics = {m["metric"]: m["value"] for m in executed.metrics}
    assert metrics["f1"] == pytest.approx(0.8333, abs=1e-4)
    assert "Synthetic fixture dataset" in executed.metrics[0]["limitations"][0]

    bad_df = pd.DataFrame({"occupancy_label": [0, None], "csi_variance_score": [0.1, 0.9]})
    with pytest.raises(ValueError, match="Missing or empty"):
        binary_detection(bad_df, threshold=0.5, label_col="occupancy_label", score_col="csi_variance_score")

    single_class_df = pd.DataFrame({"occupancy_label": [0, 0], "csi_variance_score": [0.1, 0.2]})
    with pytest.raises(ValueError, match="Both positive"):
        binary_detection(single_class_df, threshold=0.5, label_col="occupancy_label", score_col="csi_variance_score")


def test_pdf_parsing_chunking_and_exact_span_verification(tmp_path: Path) -> None:
    bundle = generate_sample_fixture_bundle()
    pdf_path = tmp_path / bundle.pdf_filename
    pdf_path.write_bytes(bundle.pdf_bytes)
    src_hash = sha256_bytes(bundle.pdf_bytes)

    parsed = parse_pdf_source(
        pdf_path=pdf_path,
        source_id="src-test-1",
        source_hash=src_hash,
        use_docling=True,
    )
    assert parsed.page_count == 2
    assert parsed.overall_quality == "good"
    assert len(parsed.blocks) >= 2

    chunks = chunk_parsed_document(parsed, source_type="literature", generation="gen-1")
    assert chunks
    needle = "normalized subcarrier variance"
    first_chunk = next(c for c in chunks if needle in c.text)
    first_block = next(b for b in parsed.blocks if b.block_id == first_chunk.block_id)

    pos = first_chunk.text.find(needle)
    assert pos >= 0
    rec = validate_span(
        candidate=EvidenceCandidate(
            chunk_id=first_chunk.chunk_id,
            start=pos,
            end=pos + len(needle),
            relation="supports",
            rationale="Matches variance metric directly.",
        ),
        chunk=first_chunk,
        block=first_block,
    )
    assert rec.exact_text == needle
    assert rec.status == "span_verified"

    with pytest.raises(ValidationError, match="out of bounds|Invalid half-open span"):
        validate_span(
            candidate=EvidenceCandidate(
                chunk_id=first_chunk.chunk_id,
                start=0,
                end=len(first_chunk.text) + 5,
                relation="supports",
                rationale="Bad end bound.",
            ),
            chunk=first_chunk,
            block=first_block,
        )

    # Encrypted & invalid PDF checks
    bad_file = tmp_path / "not_pdf.pdf"
    bad_file.write_bytes(b"HTML error page")
    with pytest.raises(ValidationError, match="not a valid PDF"):
        parse_pdf_source(pdf_path=bad_file, source_id="s2", source_hash=sha256_bytes(b"x"))

    enc_path = tmp_path / "encrypted.pdf"
    doc = pymupdf.open()  # type: ignore[no-untyped-call]
    page = doc.new_page()
    page.insert_text((72, 72), "secret")
    doc.save(
        str(enc_path),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner123",
        user_pw="user123",
    )
    doc.close()  # type: ignore[no-untyped-call]
    with pytest.raises(ValidationError, match="Encrypted PDF"):
        parse_pdf_source(pdf_path=enc_path, source_id="s3", source_hash=sha256_bytes(enc_path.read_bytes()))


def test_model_gateway_cache_consent_and_quota_enforcement(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    tree = ensure_project_tree(proj)
    repo = ProjectRepository(tree["database"] / "research.sqlite", project_id="p1")
    repo.ensure_ready()

    settings_disabled = Settings(data_root=tmp_path, allow_external_llm=False, _env_file=None)
    gw_disabled = ModelGateway(settings=settings_disabled, project_repo=repo, blobs_root=tree["sources/blobs"])

    class DemoOut(BaseModel):
        model_config = ConfigDict(extra="forbid")
        value: str

    with pytest.raises(ExternalInferenceDisabledError):
        gw_disabled.invoke_structured(
            stage_id="STG-10",
            prompt="hello",
            schema=DemoOut,
            skill_hash="a" * 64,
            input_hash="b" * 64,
        )

    class CountingFakeAdapter:
        model_name = "fixture-fake-1"
        calls = 0

        def invoke_structured(self, prompt: str, schema: type[BaseModel]) -> BaseModel:
            self.calls += 1
            return schema.model_validate({"value": "verified-phrase"})

    fake = CountingFakeAdapter()
    settings_quota = Settings(data_root=tmp_path, gemini_rpm=1, _env_file=None)
    gw = ModelGateway(
        settings=settings_quota,
        project_repo=repo,
        blobs_root=tree["sources/blobs"],
        provider_adapter=fake,
        provider_name="fixture_provider",
    )

    first = gw.invoke_structured(
        stage_id="STG-10",
        prompt="extract phrase",
        schema=DemoOut,
        skill_hash="a" * 64,
        input_hash="c" * 64,
    )
    assert first.cache_hit is False
    assert fake.calls == 1

    # Identical key hits SQLite provider_cache without touching adapter or quota
    second = gw.invoke_structured(
        stage_id="STG-10",
        prompt="extract phrase",
        schema=DemoOut,
        skill_hash="a" * 64,
        input_hash="c" * 64,
    )
    assert second.cache_hit is True
    assert fake.calls == 1

    # New uncached prompt hits RPM=1 local quota guard cleanly
    with pytest.raises(QuotaExhaustedError, match="RPM"):
        gw.invoke_structured(
            stage_id="STG-10",
            prompt="new uncached prompt",
            schema=DemoOut,
            skill_hash="a" * 64,
            input_hash="d" * 64,
        )


def test_scoped_deep_agent_blocks_builtin_execute_and_task() -> None:
    class OutSchema(BaseModel):
        model_config = ConfigDict(extra="forbid")
        note: str

    class SampleArgs(BaseModel):
        q: str

    def dummy_search(q: str) -> str:
        return f"searched:{q}"

    allowed_tool = StructuredTool.from_function(
        func=dummy_search,
        name="hybrid_search",
        args_schema=SampleArgs,
        description="Search index",
    )
    class _BindableFakeChatModel(GenericFakeChatModel):
        def bind_tools(self, tools: object, **kwargs: object) -> _BindableFakeChatModel:
            return self

    fake_model = _BindableFakeChatModel(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[{"name": "execute", "args": {"command": "whoami"}, "id": "tc-exec-1"}],
                ),
                AIMessage(
                    content="",
                    tool_calls=[{"name": "OutSchema", "args": {"note": "blocked_handled"}, "id": "tc-out-1"}],
                ),
            ]
        )
    )
    spec = STAGES_BY_ID["STG-10"]
    built = build_scoped_stage_agent(
        spec=spec,
        model=fake_model,
        skills_root=Path.cwd() / "skills",
        tools=[allowed_tool],
        output_schema=OutSchema,
        ctx=ToolContext(
            project_id=new_uuid(),
            run_id=new_uuid(),
            stage_id="STG-10",
            stage_slug=spec.slug,
            attempt_id=new_uuid(),
            config_hash="e" * 64,
        ),
    )
    out = built.graph.invoke(
        {"messages": [{"role": "user", "content": "test"}], "files": built.virtual_files},
        config={"recursion_limit": 20},
    )
    # Inspect tool messages proving execute was blocked before invocation
    msgs_text = "\n".join(str(getattr(m, "content", "")) for m in out["messages"])
    assert "disallowed_tool" in msgs_text
    assert json.loads(out["structured_response"].model_dump_json())["note"] == "blocked_handled"


def test_manuscript_renderer_enforces_verified_evidence_and_results() -> None:
    doc = SectionDocument(
        section_id="sec-1",
        section_kind="empirical_evaluation",
        title="Evaluation",
        is_synthetic=True,
        blocks=[
            Paragraph(
                block_id="p1",
                runs=[
                    TextRun(text="Precision "),
                    ResultRun(result_id="res-1", format="percent_1"),
                    TextRun(text=" supports "),
                    CitationRun(evidence_ids=["ev-1"]),
                    TextRun(text="."),
                ],
                claim_ids=["c1"],
            )
        ],
    )
    md = render_section_markdown(
        doc,
        evidence_citations={"ev-1": "src:abc:p1"},
        result_values={"res-1": 0.8333},
    )
    assert "Sample workspace · synthetic research" in md
    assert "83.3%" in md
    assert "[src:abc:p1]" in md

    with pytest.raises(ValidationError, match="unverified_citation_reference|Unverified"):
        render_section_markdown(doc, evidence_citations={}, result_values={"res-1": 0.8333})
