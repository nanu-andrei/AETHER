"""Tests for configuration validation, placeholder safety, and secret redaction."""

from __future__ import annotations

from pathlib import Path

import pytest

from aether.config import Settings, expand_declared_placeholders, load_project_config
from aether.domain.errors import ConfigError


def test_settings_require_key_and_model_for_external_llm() -> None:
    with pytest.raises(ValueError, match="Set GEMINI_API_KEY"):
        Settings(allow_external_llm=True, gemini_api_key=None, gemini_model=None, _env_file=None)


def test_settings_public_summary_and_hash_never_leak_secret() -> None:
    secret_val = "AIzaSyTestSecretTokenValue123456"  # noqa: S105
    s = Settings(
        gemini_api_key=secret_val,
        gemini_model="gemini-3.8-flash",
        allow_external_llm=True,
        _env_file=None,
    )
    summary = s.public_summary()
    assert summary["gemini_key_present"] is True
    assert secret_val not in repr(summary)
    assert s.config_hash() == s.config_hash()


def test_project_yaml_rejects_unknown_fields_and_undeclared_placeholders(tmp_path: Path) -> None:
    bad_extra = tmp_path / "extra.yaml"
    bad_extra.write_text(
        "project:\n  id: demo-proj\nresearch:\n  objective: Investigate CSI sensing.\nunknown_key: 1\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Invalid project.yaml schema"):
        load_project_config(bad_extra)

    bad_var = tmp_path / "badvar.yaml"
    bad_var.write_text(
        "project:\n  id: demo-proj\nresearch:\n  objective: Use ${GEMINI_API_KEY} here.\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Disallowed or undeclared placeholder"):
        load_project_config(bad_var, env={"GEMINI_API_KEY": "secret"})


def test_project_yaml_expands_declared_placeholders(tmp_path: Path) -> None:
    good = tmp_path / "good.yaml"
    good.write_text(
        "project:\n  id: wifi-csi\nresearch:\n  objective: Study Wi-Fi CSI sensing.\nllm:\n  model: ${AETHER_GEMINI_MODEL}\n",
        encoding="utf-8",
    )
    cfg = load_project_config(good, env={"AETHER_GEMINI_MODEL": "gemini-3.8-flash"})
    assert cfg.llm.model == "gemini-3.8-flash"
    assert cfg.validation.require_verified_citations is True
    assert cfg.llm.allow_paid_fallback is False
    assert expand_declared_placeholders("plain", env={}) == "plain"


def test_settings_and_project_config_reject_paid_models_bad_dev_origin_and_bad_urls(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="paid-only"):
        Settings(gemini_model="gemini-4-carbon", allow_external_llm=False, _env_file=None)

    with pytest.raises(ValueError, match="AETHER_DEV_ORIGIN"):
        Settings(dev_origin="https://evil.example:3000", _env_file=None)

    s_ok = Settings(dev_origin="http://localhost:3000/", _env_file=None)
    assert s_ok.dev_origin == "http://localhost:3000"

    bad_proj = tmp_path / "bad_proj.yaml"
    bad_proj.write_text(
        "project:\n  id: demo-proj\nresearch:\n  objective: Study sensing.\nllm:\n  model: gemini-4-carbon\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Invalid project.yaml schema"):
        load_project_config(bad_proj)

    bad_url = tmp_path / "bad_url.yaml"
    bad_url.write_text(
        "project:\n  id: demo-proj\nresearch:\n  objective: Study sensing.\n  selected_papers:\n    - url: javascript:alert(1)\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Invalid project.yaml schema"):
        load_project_config(bad_url)
