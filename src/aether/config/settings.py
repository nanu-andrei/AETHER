"""Validated application settings and non-secret capability summaries."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from aether.domain.ids import sha256_json
from aether.llm.catalog import validate_free_tier_model_name

GEMINI_TERMS_NOTICE = (
    "Gemini Developer API free tier is for local personal use only. Under Gemini API terms "
    "(effective 2026-03-23), public end-user distribution in the EEA, Switzerland, and UK "
    "requires a paid billing-backed project, and unpaid quota prompts outside restricted "
    "regions may be used by Google to improve products. Keep allow_external_llm=False until "
    "explicitly approved; never send raw datasets, credentials, or sensitive identifiers."
)


class Settings(BaseSettings):
    """Application settings loaded from environment / .env without leaking secrets."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    data_root: Path = Field(
        default=Path("./projects"),
        validation_alias=AliasChoices("AETHER_DATA_ROOT", "DATA_ROOT"),
    )
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "AETHER_GEMINI_API_KEY"),
    )
    gemini_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("AETHER_GEMINI_MODEL", "GEMINI_MODEL"),
    )
    openalex_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENALEX_API_KEY", "AETHER_OPENALEX_API_KEY"),
    )
    semantic_scholar_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("SEMANTIC_SCHOLAR_API_KEY", "AETHER_SEMANTIC_SCHOLAR_API_KEY"),
    )
    unpaywall_email: str | None = Field(
        default=None,
        validation_alias=AliasChoices("UNPAYWALL_EMAIL", "AETHER_UNPAYWALL_EMAIL"),
    )

    gemini_rpm: int = Field(default=1, ge=1, validation_alias="AETHER_GEMINI_RPM")
    gemini_tpm: int | None = Field(default=None, gt=0, validation_alias="AETHER_GEMINI_TPM")
    gemini_rpd: int | None = Field(default=None, gt=0, validation_alias="AETHER_GEMINI_RPD")
    max_llm_attempts: int = Field(default=3, ge=1, le=5)
    max_agent_model_calls: int = Field(default=8, ge=1, le=30)
    max_agent_tool_calls: int = Field(default=20, ge=1, le=100)
    port: int = Field(default=8765, ge=1024, le=65535, validation_alias="AETHER_PORT")
    max_pdf_bytes: int = Field(default=50 * 1024 * 1024, gt=0)
    allow_external_llm: bool = Field(default=False, validation_alias="AETHER_ALLOW_EXTERNAL_LLM")
    dev_origin: str | None = Field(default=None, validation_alias="AETHER_DEV_ORIGIN")
    sample_mode_allowed: bool = Field(default=False, validation_alias="AETHER_SAMPLE_MODE_ALLOWED")
    local_device: str = Field(default="auto", validation_alias="AETHER_LOCAL_DEVICE")
    embedding_batch_size: int = Field(default=8, ge=1, le=128)

    @model_validator(mode="after")
    def validate_llm(self) -> Settings:
        if self.gemini_model is not None:
            cleaned_model = self.gemini_model.strip()
            self.gemini_model = validate_free_tier_model_name(cleaned_model) if cleaned_model else None
        if self.dev_origin is not None:
            cleaned_origin = self.dev_origin.strip()
            if not cleaned_origin:
                self.dev_origin = None
            else:
                parsed = urlsplit(cleaned_origin)
                host = (parsed.hostname or "").lower()
                if (
                    parsed.scheme.lower() != "http"
                    or host not in {"127.0.0.1", "localhost"}
                    or parsed.port is None
                    or not (1024 <= parsed.port <= 65535)
                    or parsed.path not in {"", "/"}
                    or parsed.query
                    or parsed.fragment
                    or parsed.username
                    or parsed.password
                ):
                    raise ValueError(
                        "AETHER_DEV_ORIGIN must be a bare loopback HTTP origin with port 1024..65535"
                    )
                self.dev_origin = f"http://{host}:{parsed.port}"
        if self.unpaywall_email is not None and not self.unpaywall_email.strip():
            self.unpaywall_email = None
        if self.allow_external_llm and not (self.has_gemini_key() and self.gemini_model):
            raise ValueError(
                "Set GEMINI_API_KEY and verified free AETHER_GEMINI_MODEL before enabling allow_external_llm"
            )
        return self

    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value().strip())

    def resolved_data_root(self, base_dir: Path | None = None) -> Path:
        root = self.data_root
        if not root.is_absolute():
            anchor = base_dir if base_dir is not None else Path.cwd()
            root = anchor / root
        return root.resolve()

    def public_summary(self) -> dict[str, Any]:
        """Return strictly non-secret configuration state for diagnostics and hashing."""
        return {
            "data_root": str(self.data_root),
            "gemini_key_present": self.has_gemini_key(),
            "gemini_model": self.gemini_model,
            "openalex_key_present": bool(
                self.openalex_api_key and self.openalex_api_key.get_secret_value().strip()
            ),
            "semantic_scholar_key_present": bool(
                self.semantic_scholar_api_key
                and self.semantic_scholar_api_key.get_secret_value().strip()
            ),
            "unpaywall_email_configured": bool(self.unpaywall_email),
            "gemini_rpm": self.gemini_rpm,
            "gemini_tpm": self.gemini_tpm,
            "gemini_rpd": self.gemini_rpd,
            "max_llm_attempts": self.max_llm_attempts,
            "max_agent_model_calls": self.max_agent_model_calls,
            "max_agent_tool_calls": self.max_agent_tool_calls,
            "port": self.port,
            "max_pdf_bytes": self.max_pdf_bytes,
            "allow_external_llm": self.allow_external_llm,
            "sample_mode_allowed": self.sample_mode_allowed,
            "local_device": self.local_device,
            "embedding_batch_size": self.embedding_batch_size,
        }

    def config_hash(self) -> str:
        """Compute deterministic hash of non-secret settings."""
        return sha256_json(self.public_summary())
