"""Security tests for Gemini free-tier model allowlists, consent gating, and secret redaction."""

from __future__ import annotations

import pytest

from aether.config import Settings
from aether.domain.errors import ConfigError, ExternalInferenceDisabledError
from aether.llm import (
    make_gemini_model,
    probe_gemini_live,
    redact_provider_error,
    validate_free_tier_model_name,
)


def test_free_tier_model_allowlist_blocks_paid_and_unknown_models() -> None:
    assert validate_free_tier_model_name("models/Gemini-3.8-Flash") == "gemini-3.8-flash"

    with pytest.raises(ConfigError, match="paid-only"):
        validate_free_tier_model_name("gemini-4-carbon")

    with pytest.raises(ConfigError, match="verified free-tier allowlist"):
        validate_free_tier_model_name("gemini-experimental-unknown")


def test_external_llm_and_live_probe_require_explicit_consent() -> None:
    s = Settings(
        gemini_api_key="AIzaSyFakeTestValue1234567890",  # noqa: S106
        gemini_model="gemini-3.8-flash",
        allow_external_llm=False,
        _env_file=None,
    )
    with pytest.raises(ExternalInferenceDisabledError):
        make_gemini_model(s)
    with pytest.raises(ExternalInferenceDisabledError):
        probe_gemini_live(s)


def test_redact_provider_error_strips_keys_headers_and_bearer_tokens() -> None:
    exc = RuntimeError(
        "Request failed at https://api.example/?KEY=secret123&x-goog-api-key:tok999 "
        '{"x-goog-api-key": "jsonsecret888", "Authorization": "Bearer jwt-token-abc"} '
        "token=AIzaSySensitiveLeakValue123456"
    )
    redacted = redact_provider_error(exc)
    assert "secret123" not in redacted
    assert "tok999" not in redacted
    assert "jsonsecret888" not in redacted
    assert "jwt-token-abc" not in redacted
    assert "AIzaSySensitiveLeakValue123456" not in redacted
    assert "[REDACTED" in redacted


def test_probe_explicit_model_does_not_silently_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    import google.genai as genai_mod

    class FakeModels:
        def list(self) -> list[object]:
            return [
                types.SimpleNamespace(name="models/gemini-3.6-flash"),
                types.SimpleNamespace(name="models/gemini-3.8-flash"),
            ]

    monkeypatch.setattr(genai_mod, "Client", lambda **kwargs: types.SimpleNamespace(models=FakeModels()))

    attempted: list[str | None] = []

    def fake_make_model(cfg: Settings, *, timeout_seconds: int = 45) -> object:
        assert timeout_seconds > 0
        attempted.append(cfg.gemini_model)

        class _Structured:
            def invoke(self, _prompt: str) -> object:
                if cfg.gemini_model == "gemini-3.8-flash":
                    raise RuntimeError("503 UNAVAILABLE")
                return {"status": "ok", "echo": "aether-smoke"}

        class _Llm:
            def with_structured_output(self, _schema: object) -> _Structured:
                return _Structured()

        return _Llm()

    monkeypatch.setattr("aether.llm.provider.make_gemini_model", fake_make_model)

    # Configured explicit model stays pinned and does not silently fall back
    explicit = Settings(
        gemini_api_key="AIzaSyFakeTestValue1234567890",  # noqa: S106
        gemini_model="gemini-3.8-flash",
        allow_external_llm=False,
        _env_file=None,
    )
    res_explicit = probe_gemini_live(explicit, consent_acknowledged=True)
    assert res_explicit["ok"] is False
    assert attempted == ["gemini-3.8-flash"]
    assert "gemini-3.6-flash" in res_explicit["available_free_models"]

    # Unconfigured discovery tries free-tier candidates cleanly
    attempted.clear()
    unconfigured = Settings(
        gemini_api_key="AIzaSyFakeTestValue1234567890",  # noqa: S106
        gemini_model=None,
        allow_external_llm=False,
        _env_file=None,
    )
    res_auto = probe_gemini_live(unconfigured, consent_acknowledged=True)
    assert res_auto["ok"] is True
    assert res_auto["model"] == "gemini-3.6-flash"
    assert attempted == ["gemini-3.6-flash"]
