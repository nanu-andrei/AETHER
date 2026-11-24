"""Configuration and strict project YAML contracts."""

from aether.config.project_config import (
    ALLOWED_YAML_PLACEHOLDERS,
    ProjectConfig,
    expand_declared_placeholders,
    load_project_config,
)
from aether.config.settings import GEMINI_TERMS_NOTICE, Settings

__all__ = [
    "ALLOWED_YAML_PLACEHOLDERS",
    "GEMINI_TERMS_NOTICE",
    "ProjectConfig",
    "Settings",
    "expand_declared_placeholders",
    "load_project_config",
]
