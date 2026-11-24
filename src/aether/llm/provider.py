"""Gemini Developer API gateway, verified free-tier model catalog, and live smoke probe."""

from __future__ import annotations

import re
from typing import Any

from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, ConfigDict, Field

from aether.config.settings import Settings
from aether.domain.errors import ConfigError, ExternalInferenceDisabledError
from aether.llm.catalog import (
    KNOWN_PAID_ONLY_MODELS,
    VERIFIED_FREE_TIER_MODELS,
    validate_free_tier_model_name,
)

__all__ = [
    "KNOWN_PAID_ONLY_MODELS",
    "SmokeProbeOutput",
    "VERIFIED_FREE_TIER_MODELS",
    "make_gemini_model",
    "probe_gemini_live",
    "redact_provider_error",
    "validate_free_tier_model_name",
]

_KEY_QUERY_RE = re.compile(
    r"(?i)(['\"]?(?:x-goog-api-key|api_key|key)['\"]?\s*[=:]\s*['\"]?)([^\s'\"&,;}{]+)"
)
_BEARER_RE = re.compile(r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*['\"]?bearer\s+)([^\s'\";}{]+)")
_AIZA_RE = re.compile(r"AIza[0-9A-Za-z_-]{8,}")


class SmokeProbeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(description="Literal string ok")
    echo: str = Field(description="Short confirmation token")


def make_gemini_model(
    settings: Settings,
    *,
    timeout_seconds: int = 45,
) -> ChatGoogleGenerativeAI:
    """Construct the single worker ChatGoogleGenerativeAI instance (Developer API only, no paid fallback)."""
    if not settings.allow_external_llm:
        raise ExternalInferenceDisabledError()
    if not settings.has_gemini_key() or settings.gemini_api_key is None:
        raise ConfigError("GEMINI_API_KEY is not configured", code="missing_gemini_api_key")
    if not settings.gemini_model:
        raise ConfigError("AETHER_GEMINI_MODEL is not configured", code="missing_gemini_model")

    model_name = validate_free_tier_model_name(settings.gemini_model)
    limiter = InMemoryRateLimiter(
        requests_per_second=max(0.01, settings.gemini_rpm / 60.0),
        check_every_n_seconds=0.25,
        max_bucket_size=1,
    )
    # Seed initial token so the first authorized request executes immediately rather than sleeping 60s at RPM=1.
    limiter.available_tokens = 1.0
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        vertexai=False,
        max_retries=0,
        timeout=timeout_seconds,
        max_output_tokens=4096,
        rate_limiter=limiter,
    )


def redact_provider_error(exc: Exception) -> str:
    """Return a safe error summary guaranteed not to echo API keys or auth query strings."""
    raw = f"{type(exc).__name__}: {exc}"
    raw = _AIZA_RE.sub("[REDACTED_KEY]", raw)
    raw = _KEY_QUERY_RE.sub(r"\1[REDACTED]", raw)
    raw = _BEARER_RE.sub(r"\1[REDACTED]", raw)
    return raw[:400]


def probe_gemini_live(
    settings: Settings,
    *,
    candidate_model: str | None = None,
    consent_acknowledged: bool = False,
) -> dict[str, Any]:
    """Perform a minimal opt-in Gemini Developer API model listing + structured output smoke test."""
    if not (settings.allow_external_llm or consent_acknowledged):
        raise ExternalInferenceDisabledError(
            "Live Gemini smoke probe requires allow_external_llm=True or explicit consent_acknowledged=True."
        )
    if not settings.has_gemini_key() or settings.gemini_api_key is None:
        return {
            "ok": False,
            "state": "unconfigured",
            "detail": "GEMINI_API_KEY is not configured.",
            "available_free_models": [],
        }

    free_matches: list[str] = []
    try:
        from google import genai

        client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            vertexai=False,
        )
        listed_names: list[str] = []
        for m in client.models.list():
            name = getattr(m, "name", None)
            if isinstance(name, str):
                short = name.removeprefix("models/").strip().lower()
                listed_names.append(short)

        free_matches = [m for m in listed_names if m in VERIFIED_FREE_TIER_MODELS]
        explicit_choice = candidate_model or settings.gemini_model
        if explicit_choice:
            candidates = [validate_free_tier_model_name(explicit_choice)]
        else:
            preferred_order = (
                "gemini-3.6-flash",
                "gemini-3.5-flash-lite",
                "gemini-3.1-flash-lite",
                "gemini-3.8-flash",
                "gemini-4-hydrogen",
                "gemini-2.5-flash",
            )
            candidates = [m for m in preferred_order if m in listed_names][:4]

        if not candidates:
            return {
                "ok": False,
                "state": "unavailable",
                "detail": "No verified free-tier Gemini model found in project model list.",
                "available_free_models": free_matches[:10],
            }

        last_detail = ""
        last_state = "unavailable"
        for chosen in candidates:
            try:
                test_settings = settings.model_copy(
                    update={"gemini_model": chosen, "allow_external_llm": True}
                )
                llm = make_gemini_model(test_settings, timeout_seconds=20)
                structured = llm.with_structured_output(SmokeProbeOutput)
                result = structured.invoke(
                    "Return JSON matching the schema with status='ok' and echo='aether-smoke'."
                )
                parsed = (
                    result
                    if isinstance(result, SmokeProbeOutput)
                    else SmokeProbeOutput.model_validate(result)
                )
                return {
                    "ok": True,
                    "state": "verified",
                    "model": chosen,
                    "free_tier_listed": chosen in VERIFIED_FREE_TIER_MODELS,
                    "structured_output_ok": parsed.status.lower() == "ok",
                    "available_free_models": free_matches[:10],
                    "detail": f"Verified structured output smoke on {chosen}.",
                }
            except Exception as inner_exc:
                last_detail = redact_provider_error(inner_exc)
                last_state = (
                    "quota_hold"
                    if ("429" in last_detail or "RESOURCE_EXHAUSTED" in last_detail)
                    else "unavailable"
                )
        return {
            "ok": False,
            "state": last_state,
            "detail": last_detail,
            "available_free_models": free_matches[:10],
        }
    except Exception as exc:
        msg = redact_provider_error(exc)
        state = "quota_hold" if ("429" in msg or "RESOURCE_EXHAUSTED" in msg) else "unavailable"
        return {
            "ok": False,
            "state": state,
            "detail": msg,
            "available_free_models": free_matches[:10],
        }
