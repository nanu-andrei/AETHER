"""Single-owner ModelGateway enforcing consent, quota reservation, caching, and safe fault handling."""

from __future__ import annotations

import json
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from aether.config.settings import Settings
from aether.domain.errors import (
    ExternalInferenceDisabledError,
    QuotaExhaustedError,
    ValidationError,
)
from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.llm.provider import make_gemini_model, redact_provider_error
from aether.storage.blobs import put_blob_bytes
from aether.storage.repositories import ProjectRepository


class GatewayModelAdapter(Protocol):
    model_name: str

    def invoke_structured(self, prompt: str, schema: type[BaseModel]) -> BaseModel: ...


class LiveGeminiAdapter:
    """Wraps the single ChatGoogleGenerativeAI factory with strict structured output invocation."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.llm = make_gemini_model(settings)
        self.model_name = settings.gemini_model or "gemini-unknown"

    def invoke_structured(self, prompt: str, schema: type[BaseModel]) -> BaseModel:
        structured = self.llm.with_structured_output(schema)
        raw = structured.invoke(prompt)
        return raw if isinstance(raw, schema) else schema.model_validate(raw)


@dataclass
class GatewayCallResult:
    output: BaseModel
    cache_hit: bool
    provider: str
    model: str
    request_hash: str
    tokens_used: int


class ModelGateway:
    """Centralized LLM access boundary with SQLite cache, rolling quota accounting, and safe retries."""

    def __init__(
        self,
        *,
        settings: Settings,
        project_repo: ProjectRepository,
        blobs_root: Path,
        provider_adapter: GatewayModelAdapter | None = None,
        provider_name: str = "gemini_developer_api",
    ) -> None:
        self.settings = settings
        self.repo = project_repo
        self.blobs_root = blobs_root
        self._lock = threading.Lock()
        self._adapter = provider_adapter
        self.provider_name = provider_name

    def _resolve_adapter(self) -> GatewayModelAdapter:
        if self._adapter is not None:
            return self._adapter
        if not self.settings.allow_external_llm:
            raise ExternalInferenceDisabledError()
        self._adapter = LiveGeminiAdapter(self.settings)
        return self._adapter

    def _enforce_local_quota(self, *, estimated_tokens: int) -> None:
        now = utc_now()
        window_1m = (now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        window_1d = (now - timedelta(days=1)).isoformat().replace("+00:00", "Z")
        rpm_used, tpm_used, rpd_used = self.repo.summarize_provider_usage(
            since_minute_iso=window_1m,
            since_day_iso=window_1d,
        )
        if self.settings.gemini_rpd is not None and rpd_used >= self.settings.gemini_rpd:
            raise QuotaExhaustedError(
                f"Configured daily request budget ({self.settings.gemini_rpd} RPD) reached.",
                retry_after_seconds=3600,
            )
        if self.settings.gemini_tpm is not None and (tpm_used + estimated_tokens) > self.settings.gemini_tpm:
            raise QuotaExhaustedError(
                f"Configured per-minute token budget ({self.settings.gemini_tpm} TPM) would be exceeded.",
                retry_after_seconds=60,
            )
        if rpm_used >= self.settings.gemini_rpm:
            # Wait boundedly inside single-worker serialized gateway up to 5s or enter quota hold cleanly.
            raise QuotaExhaustedError(
                f"Configured per-minute request cap ({self.settings.gemini_rpm} RPM) reached.",
                retry_after_seconds=60,
            )

    def invoke_structured(
        self,
        *,
        stage_id: str,
        prompt: str,
        schema: type[BaseModel],
        skill_hash: str,
        input_hash: str,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> GatewayCallResult:
        if is_cancelled is not None and is_cancelled():
            raise ValidationError("Run cancelled before model invocation", code="run_cancelled")

        adapter = self._resolve_adapter()
        model_id = getattr(adapter, "model_name", self.settings.gemini_model or "fixture-model")
        cache_key = sha256_json(
            {
                "provider": self.provider_name,
                "model": model_id,
                "stage_id": stage_id,
                "skill_hash": skill_hash,
                "input_hash": input_hash,
                "schema": schema.__name__,
            }
        )

        cached_payload = self.repo.get_provider_cache(cache_key=cache_key)
        if cached_payload is not None:
            validated = schema.model_validate(cached_payload)
            return GatewayCallResult(
                output=validated,
                cache_hit=True,
                provider=self.provider_name,
                model=model_id,
                request_hash=cache_key,
                tokens_used=0,
            )

        estimated_tokens = max(256, (len(prompt) // 4) + 512)
        with self._lock:
            self._enforce_local_quota(estimated_tokens=estimated_tokens)
            call_id = new_uuid()
            self.repo.reserve_provider_usage(
                call_id=call_id,
                provider=self.provider_name,
                model=model_id,
                reserved_tokens=estimated_tokens,
                request_hash=cache_key,
            )

        last_exc: Exception | None = None
        max_attempts = max(1, min(self.settings.max_llm_attempts, 3))
        for attempt in range(1, max_attempts + 1):
            if is_cancelled is not None and is_cancelled():
                self.repo.finalize_provider_usage(call_id=call_id, actual_tokens=0, status="cancelled")
                raise ValidationError("Run cancelled during inference retries", code="run_cancelled")
            try:
                output = adapter.invoke_structured(prompt, schema)
                validated = schema.model_validate(output.model_dump(mode="python"))
                raw_bytes = json.dumps(validated.model_dump(mode="json"), sort_keys=True).encode("utf-8")
                digest, _ = put_blob_bytes(self.blobs_root, raw_bytes)
                rel_path = f"sources/blobs/{digest[:2]}/{digest}"
                art_id = new_uuid()
                self.repo.register_artifact(
                    ArtifactRecord(
                        artifact_id=art_id,
                        kind="ProviderCachedOutput",
                        relative_path=rel_path,
                        sha256=digest,
                        bytes=len(raw_bytes),
                        schema_version=1,
                        producer_stage=stage_id,
                        created_at=utc_now(),
                    )
                )
                self.repo.put_provider_cache(
                    cache_key=cache_key,
                    provider=self.provider_name,
                    artifact_id=art_id,
                    metadata={"model": model_id, "schema": schema.__name__, "cached_at": utc_now_iso()},
                )
                actual_tokens = max(64, (len(prompt) + len(raw_bytes)) // 4)
                self.repo.finalize_provider_usage(
                    call_id=call_id,
                    actual_tokens=actual_tokens,
                    status="succeeded",
                )
                return GatewayCallResult(
                    output=validated,
                    cache_hit=False,
                    provider=self.provider_name,
                    model=model_id,
                    request_hash=cache_key,
                    tokens_used=actual_tokens,
                )
            except Exception as exc:
                last_exc = exc
                safe_msg = redact_provider_error(exc)
                if "429" in safe_msg or "RESOURCE_EXHAUSTED" in safe_msg or isinstance(exc, QuotaExhaustedError):
                    self.repo.finalize_provider_usage(call_id=call_id, actual_tokens=0, status="quota_hold")
                    retry_after = getattr(exc, "retry_after_seconds", 60)
                    raise QuotaExhaustedError(
                        f"Provider quota exceeded: {safe_msg}",
                        retry_after_seconds=retry_after,
                    ) from exc
                is_transient = any(tok in safe_msg for tok in ("500", "502", "503", "504", "Timeout", "DEADLINE"))
                if not is_transient or attempt >= max_attempts:
                    self.repo.finalize_provider_usage(call_id=call_id, actual_tokens=0, status="failed")
                    raise ValidationError(f"Provider inference failed: {safe_msg}", code="provider_inference_failed") from exc
                delay = min(5.0, (0.5 * (2 ** (attempt - 1))) + random.uniform(0.0, 0.25))  # noqa: S311
                time.sleep(delay)

        raise ValidationError(f"Inference failed: {redact_provider_error(last_exc or RuntimeError('unknown'))}")
