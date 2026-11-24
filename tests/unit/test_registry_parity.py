"""Tests for stage, skill, tool registry parity and release traceability requirements."""

from __future__ import annotations

from pathlib import Path

from aether.agents.tool_registry import TOOL_SPECS, TOOLS_BY_NAME, verify_registry_parity
from aether.release.evaluator import load_mandatory_requirement_ids
from aether.workflow.registry import AUXILIARY_SKILL_SPECS, STAGE_SPECS

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_all_20_stages_5_aux_skills_and_tools_parity() -> None:
    summary = verify_registry_parity(REPO_ROOT / "skills")
    assert summary["stages"] == 20
    assert summary["auxiliary_skills"] == 5
    assert summary["loaded_skills"] == 25
    assert summary["tools"] == len(TOOL_SPECS)
    assert len(STAGE_SPECS) == 20
    assert len(AUXILIARY_SKILL_SPECS) == 5
    assert TOOLS_BY_NAME["save_checkpoint"].llm_visible is False
    assert TOOLS_BY_NAME["hybrid_search"].llm_visible is True


def test_requirements_yaml_and_json_mandatory_ids_match() -> None:
    ids = load_mandatory_requirement_ids(
        requirements_yaml_path=REPO_ROOT / "docs" / "acceptance" / "requirements.yaml",
        requirements_json_path=REPO_ROOT / "docs" / "requirements.json",
    )
    assert len(ids) == 78
    assert "REL-001" in ids
    assert "REL-032" in ids
    assert "STG-20" in ids
    assert "AUX-05" in ids
    assert "UI-09" in ids
    assert "TOOL-MEMORY" in ids
