"""Strict project.yaml validation, safe ${VAR} expansion, and deterministic config hashing."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aether.domain.errors import ConfigError
from aether.domain.ids import SLUG_RE, sha256_json
from aether.llm.catalog import validate_free_tier_model_name

_PLACEHOLDER_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

ALLOWED_YAML_PLACEHOLDERS: frozenset[str] = frozenset(
    {
        "GEMINI_MODEL",
        "AETHER_GEMINI_MODEL",
        "AETHER_DATA_ROOT",
        "UNPAYWALL_EMAIL",
    }
)


class _StrictYamlSection(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectIdentityConfig(_StrictYamlSection):
    id: str = Field(pattern=SLUG_RE.pattern)
    language: str = Field(default="en", min_length=2, max_length=16)


class SelectedPaperInput(_StrictYamlSection):
    title: str | None = None
    doi: str | None = None
    url: str | None = None
    local_path: str | None = None

    @model_validator(mode="after")
    def require_one_identifier(self) -> SelectedPaperInput:
        for attr in ("title", "doi", "url", "local_path"):
            val = getattr(self, attr)
            if isinstance(val, str):
                cleaned = val.strip()
                setattr(self, attr, cleaned or None)
        if not any((self.title, self.doi, self.url, self.local_path)):
            raise ValueError("Selected paper must specify at least one of title, doi, url, or local_path")
        if self.url is not None:
            parsed = urlsplit(self.url)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or any(c.isspace() for c in self.url):
                raise ValueError("Selected paper URL must be a valid http:// or https:// URL")
        if self.local_path is not None:
            lp = Path(self.local_path)
            if "\x00" in self.local_path or ".." in lp.parts or lp.is_absolute() or bool(lp.drive) or bool(lp.root):
                raise ValueError("Selected paper local_path must be a relative path inside project storage")
        return self


class ResearchScopeConfig(_StrictYamlSection):
    objective: str = Field(min_length=5, max_length=4000)
    original_work: str = Field(default="./original_work")
    selected_papers: list[SelectedPaperInput] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class DiscoveryConfig(_StrictYamlSection):
    enabled: bool = True
    max_candidates: int = Field(default=100, ge=1, le=500)
    max_auto_selected: int = Field(default=30, ge=0, le=200)
    citation_expansion_depth: int = Field(default=1, ge=0, le=2)
    open_access_only: bool = True
    require_selected_paper_resolution: bool = True


class RagConfig(_StrictYamlSection):
    dense_model: str = Field(default="BAAI/bge-m3")
    dense_revision: str | None = None
    reranker_model: str = Field(default="BAAI/bge-reranker-v2-m3")
    reranker_revision: str | None = None
    chunk_tokens: int = Field(default=700, ge=100, le=4000)
    overlap_tokens: int = Field(default=100, ge=0, le=1000)
    parent_context_tokens: int = Field(default=2000, ge=200, le=8000)
    dense_candidates: int = Field(default=30, ge=1, le=200)
    sparse_candidates: int = Field(default=30, ge=1, le=200)
    rerank_candidates: int = Field(default=30, ge=1, le=200)
    top_k: int = Field(default=10, ge=1, le=50)
    max_retrieval_attempts: int = Field(default=3, ge=1, le=10)


class ProjectLlmConfig(_StrictYamlSection):
    model: str = Field(default="")
    max_concurrency: int = Field(default=1, ge=1, le=1)
    max_attempts: int = Field(default=3, ge=1, le=5)
    max_tool_calls_per_agent: int = Field(default=20, ge=1, le=100)
    allow_paid_fallback: Literal[False] = False

    @field_validator("model")
    @classmethod
    def validate_model_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        return validate_free_tier_model_name(cleaned)


class ManuscriptConfig(_StrictYamlSection):
    format: Literal["ieee", "acm", "generic"] = "ieee"
    target_pages: int = Field(default=8, ge=1, le=60)


class ValidationConfig(_StrictYamlSection):
    max_revision_attempts_per_section: int = Field(default=3, ge=1, le=10)
    require_verified_citations: Literal[True] = True
    require_verified_results: Literal[True] = True
    require_human_approval: Literal[True] = True


class ExecutionConfig(_StrictYamlSection):
    checkpointing: Literal[True] = True
    cache_enabled: bool = True


def _default_allowed_ranks() -> list[Literal["A*", "A", "B"]]:
    return ["A*", "A", "B"]


def _default_preferred_ranks() -> list[Literal["A*", "A", "B"]]:
    return ["A*", "A"]


class WritingStyleConfig(_StrictYamlSection):
    enabled: bool = True
    ranking_system: str = "ICORE"
    ranking_snapshot: str = "ICORE2026"
    allowed_ranks: list[Literal["A*", "A", "B"]] = Field(default_factory=_default_allowed_ranks)
    preferred_ranks: list[Literal["A*", "A", "B"]] = Field(default_factory=_default_preferred_ranks)
    required_article_type: Literal["full_research"] = "full_research"
    min_profiled_exemplars: int = Field(default=5, ge=1, le=30)
    target_profiled_exemplars: int = Field(default=10, ge=1, le=50)
    min_preferred_rank_exemplars: int = Field(default=3, ge=0, le=30)
    prefer_recent_years: int = Field(default=5, ge=1, le=30)
    max_exemplars: int = Field(default=15, ge=1, le=50)
    min_distinct_author_groups: int = Field(default=3, ge=1, le=20)
    require_rights_review: Literal[True] = True
    allow_uncalibrated_draft_with_explicit_label: bool = True
    style_only_context: Literal["abstracted_profiles"] = "abstracted_profiles"
    raw_example_prose_in_writer_prompt: Literal[False] = False
    require_originality_review: Literal[True] = True
    profile_version: int = Field(default=1, ge=1)


class ProjectConfig(_StrictYamlSection):
    """Canonical project.yaml schema enforcing Ch. 4 and Ch. 36 invariants."""

    project: ProjectIdentityConfig
    research: ResearchScopeConfig
    discovery: DiscoveryConfig = Field(default_factory=DiscoveryConfig)
    rag: RagConfig = Field(default_factory=RagConfig)
    llm: ProjectLlmConfig = Field(default_factory=ProjectLlmConfig)
    manuscript: ManuscriptConfig = Field(default_factory=ManuscriptConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    writing_style: WritingStyleConfig = Field(default_factory=WritingStyleConfig)

    def config_hash(self) -> str:
        return sha256_json(self.model_dump(mode="json"))


def expand_declared_placeholders(
    value: Any,
    *,
    env: dict[str, str] | None = None,
    allowed_vars: frozenset[str] = ALLOWED_YAML_PLACEHOLDERS,
) -> Any:
    """Safely expand only explicitly declared ${VAR} placeholders in YAML strings."""
    source_env = env if env is not None else dict(os.environ)

    if isinstance(value, str):
        def _replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            if var_name not in allowed_vars:
                raise ConfigError(
                    f"Disallowed or undeclared placeholder ${{{var_name}}} in project config",
                    code="disallowed_config_placeholder",
                )
            return source_env.get(var_name, "")

        return _PLACEHOLDER_RE.sub(_replace, value)
    if isinstance(value, list):
        return [expand_declared_placeholders(item, env=source_env, allowed_vars=allowed_vars) for item in value]
    if isinstance(value, dict):
        return {
            k: expand_declared_placeholders(v, env=source_env, allowed_vars=allowed_vars)
            for k, v in value.items()
        }
    return value


def load_project_config(path: Path, *, env: dict[str, str] | None = None) -> ProjectConfig:
    """Parse, expand safe placeholders, and strictly validate a project.yaml file."""
    try:
        raw_text = path.read_text(encoding="utf-8")
        raw_obj = yaml.safe_load(raw_text)
    except Exception as exc:
        raise ConfigError(f"Failed to read project config: {exc}") from exc

    if not isinstance(raw_obj, dict):
        raise ConfigError("project.yaml root must be a YAML mapping")

    expanded = expand_declared_placeholders(raw_obj, env=env)
    try:
        return ProjectConfig.model_validate(expanded)
    except Exception as exc:
        raise ConfigError(f"Invalid project.yaml schema: {exc}") from exc
