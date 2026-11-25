"""Opt-in live free-tier Gemini ModelGateway test recording SQLite usage and cache."""

from __future__ import annotations

from pathlib import Path

import pytest

from aether.config import Settings
from aether.domain.ids import sha256_json
from aether.llm.gateway import ModelGateway
from aether.storage.paths import ensure_project_tree
from aether.storage.repositories import ProjectRepository
from aether.workflow.vertical_slice import ExtractedEvidenceProposal


@pytest.mark.live
def test_m1_gateway_live_free_tier_usage_and_cache(tmp_path: Path) -> None:
    base = Settings()
    if not base.has_gemini_key():
        pytest.skip("GEMINI_API_KEY not configured for live M1 gateway test")

    # Explicitly bind a verified free-tier model and consent only inside opt-in @pytest.mark.live
    settings = base.model_copy(
        update={
            "data_root": tmp_path,
            "gemini_model": base.gemini_model or "gemini-3.5-flash-lite",
            "allow_external_llm": True,
        }
    )
    tree = ensure_project_tree(tmp_path / "live-proj")
    repo = ProjectRepository(tree["database"] / "research.sqlite", project_id="live-m1")
    repo.ensure_ready()

    gw = ModelGateway(
        settings=settings,
        project_repo=repo,
        blobs_root=tree["sources/blobs"],
    )
    prompt = (
        "From this snippet, return concise structured phrases: "
        "'Normalized subcarrier variance reliably separates occupancy; "
        "metallic door motion caused 14 percent multipath false positives.'"
    )
    res1 = gw.invoke_structured(
        stage_id="STG-10",
        prompt=prompt,
        schema=ExtractedEvidenceProposal,
        skill_hash="a" * 64,
        input_hash=sha256_json({"snippet": "m1-live"}),
    )
    assert res1.cache_hit is False
    assert res1.tokens_used > 0
    assert isinstance(res1.output, ExtractedEvidenceProposal)
    assert len(res1.output.support_phrase) >= 5

    # Second identical call hits SQLite provider_cache cleanly without hitting Gemini
    res2 = gw.invoke_structured(
        stage_id="STG-10",
        prompt=prompt,
        schema=ExtractedEvidenceProposal,
        skill_hash="a" * 64,
        input_hash=sha256_json({"snippet": "m1-live"}),
    )
    assert res2.cache_hit is True
    assert res2.output == res1.output
