"""Construct interchangeable task execution backends without changing auth."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from research_idea.backend_types import Backend, BackendError
from research_idea.agent_models import API_PRESETS, api_settings
from .api import APIBackend
from .cli import ClaudeBackend, CodexBackend
from .antigravity import AntigravityBackend


def make_backend(config: dict[str, Any], workspace: Path) -> Backend:
    name = config.get("backend", "codex")
    if name == "codex":
        return CodexBackend(config, workspace)
    if name == "claude":
        return ClaudeBackend(config, workspace)
    if name == "antigravity":
        return AntigravityBackend(config, workspace)
    if name in (*API_PRESETS, "api"):
        return APIBackend(api_settings(config), workspace)
    raise BackendError(f"Unsupported backend: {name!r}")


__all__ = ["make_backend", "CodexBackend", "ClaudeBackend", "AntigravityBackend", "APIBackend"]
