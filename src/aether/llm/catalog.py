"""Verified free-tier Gemini model catalog and allowlist validation."""

from __future__ import annotations

from aether.domain.errors import ConfigError

# Verified Gemini Developer API free-tier eligible models (checked 2026-11-25 against ai.google.dev).
# Paid-only models (e.g. gemini-4-carbon, gemini-4-argon, gemini-4-neon, gemini-3.1-pro-preview)
# are intentionally excluded and blocked under AETHER's free-tier policy.
VERIFIED_FREE_TIER_MODELS: frozenset[str] = frozenset(
    {
        "gemini-4-hydrogen",
        "gemini-3.8-flash",
        "gemini-3.6-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash",
    }
)

KNOWN_PAID_ONLY_MODELS: frozenset[str] = frozenset(
    {
        "gemini-4-carbon",
        "gemini-4-argon",
        "gemini-4-neon",
        "gemini-3.1-pro-preview",
        "gemini-2.5-pro",
    }
)


def validate_free_tier_model_name(model_name: str) -> str:
    """Normalize and validate that a Gemini model is on AETHER's verified free-tier allowlist."""
    cleaned = model_name.strip().lower()
    if cleaned.startswith("models/"):
        cleaned = cleaned[len("models/") :]
    if not cleaned:
        raise ConfigError("Gemini model name cannot be empty", code="missing_gemini_model")
    if cleaned in KNOWN_PAID_ONLY_MODELS:
        raise ConfigError(
            f"Model '{cleaned}' is paid-only and blocked under AETHER free-tier policy.",
            code="paid_model_blocked",
        )
    if cleaned not in VERIFIED_FREE_TIER_MODELS:
        allowed = ", ".join(sorted(VERIFIED_FREE_TIER_MODELS))
        raise ConfigError(
            f"Model '{cleaned}' is not in AETHER's verified free-tier allowlist ({allowed}).",
            code="unverified_or_paid_model",
        )
    return cleaned
