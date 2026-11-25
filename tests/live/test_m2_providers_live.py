"""Opt-in live external provider smoke test (OpenAlex, Crossref, arXiv) without leaking secrets."""

from __future__ import annotations

import os

import pytest

from aether.academic.clients import ArxivClient, CrossrefClient, OpenAlexClient
from aether.config.settings import Settings


@pytest.mark.live
def test_m2_live_public_metadata_resolution_smoke() -> None:
    if os.getenv("AETHER_RUN_LIVE_TESTS") != "1":
        pytest.skip("Set AETHER_RUN_LIVE_TESTS=1 to run opt-in external API smoke tests.")

    settings = Settings()
    openalex = OpenAlexClient(settings)
    oa_hit = openalex.resolve_doi("10.1145/3292500.3330919")
    assert oa_hit is not None
    assert oa_hit.normalized_doi == "10.1145/3292500.3330919"

    crossref = CrossrefClient(settings)
    cr_hit = crossref.resolve_doi("10.1145/3292500.3330919")
    assert cr_hit is not None
    assert cr_hit.normalized_doi == "10.1145/3292500.3330919"

    arxiv = ArxivClient(settings)
    arx_hit = arxiv.resolve_id("1706.03762")
    assert arx_hit is not None
    assert "attention" in arx_hit.normalized_title
