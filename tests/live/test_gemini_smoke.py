"""Opt-in live Gemini Developer API smoke test (free-tier model only)."""

from __future__ import annotations

import pytest

from aether.config import Settings
from aether.llm import probe_gemini_live


@pytest.mark.live
def test_authorized_live_free_smoke() -> None:
    settings = Settings()
    if not settings.has_gemini_key():
        pytest.skip("GEMINI_API_KEY not configured for live test")
    res = probe_gemini_live(settings, consent_acknowledged=True)
    assert res["ok"] is True, f"Gemini live smoke failed: {res}"
    assert res["structured_output_ok"] is True
