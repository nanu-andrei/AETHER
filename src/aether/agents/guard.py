"""Runtime tool execution guard, budget tracker, and DeepAgents built-in tool blocker."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain.agents.middleware.types import AgentMiddleware
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from aether.agents.tool_registry import TOOLS_BY_NAME
from aether.domain.errors import SecurityBoundaryError, ValidationError

# Built-in DeepAgents tools that MUST never be invoked inside scoped stage agents.
DISALLOWED_BUILTIN_TOOLS: frozenset[str] = frozenset(
    {"execute", "task", "delete", "edit_file", "write_file"}
)


@dataclass
class ToolContext:
    project_id: str
    run_id: str
    stage_id: str
    attempt_id: str
    config_hash: str
    stage_slug: str = ""
    max_tool_calls: int = 20
    allow_external_egress: bool = False
    is_cancelled: Callable[[], bool] = field(default=lambda: False)
    on_tool_event: Callable[[str, dict[str, Any]], None] | None = None


class ToolExecutionGuard:
    """Thread-safe stage-scoped call budget, allowlist, cancellation, and truncation guard."""

    def __init__(self, ctx: ToolContext) -> None:
        self.ctx = ctx
        self._lock = threading.Lock()
        self._total_calls = 0
        self._per_tool_calls: dict[str, int] = {}

    def check_and_record(self, tool_name: str) -> None:
        if tool_name in DISALLOWED_BUILTIN_TOOLS:
            raise SecurityBoundaryError(
                f"Built-in tool '{tool_name}' is blocked inside AETHER stage agents",
                code="disallowed_builtin_tool",
            )
        if self.ctx.is_cancelled():
            raise SecurityBoundaryError("Run cancellation requested", code="run_cancelled")
        spec = TOOLS_BY_NAME.get(tool_name)
        if spec is None:
            raise SecurityBoundaryError(f"Unknown tool '{tool_name}'", code="unknown_tool")
        allowed_match = (
            self.ctx.stage_id in spec.allowed_stages
            or (bool(self.ctx.stage_slug) and self.ctx.stage_slug in spec.allowed_stages)
        )
        if not allowed_match:
            raise SecurityBoundaryError(
                f"Tool '{tool_name}' not permitted in stage {self.ctx.stage_id} ({self.ctx.stage_slug})",
                code="tool_stage_forbidden",
            )
        with self._lock:
            if self._total_calls >= self.ctx.max_tool_calls:
                raise ValidationError(
                    f"Stage tool budget exhausted ({self.ctx.max_tool_calls} calls)",
                    code="tool_budget_exhausted",
                )
            count = self._per_tool_calls.get(tool_name, 0)
            if count >= spec.max_calls_per_stage:
                raise ValidationError(
                    f"Per-tool call limit reached for '{tool_name}' ({spec.max_calls_per_stage})",
                    code="tool_limit_reached",
                )
            self._total_calls += 1
            self._per_tool_calls[tool_name] = count + 1

    def format_result(self, tool_name: str, payload: Any) -> Any:
        spec = TOOLS_BY_NAME.get(tool_name)
        limit = spec.max_response_chars if spec else 32000
        serialized = json.dumps(payload, ensure_ascii=False, default=str)
        if len(serialized) <= limit:
            return payload
        return {
            "truncated": True,
            "max_chars": limit,
            "preview": serialized[: limit - 64],
        }


class AetherToolGuardMiddleware(AgentMiddleware[Any, Any, Any]):
    """LangChain middleware blocking DeepAgents built-in OS/delegation tools and auditing tool calls."""

    def __init__(self, guard: ToolExecutionGuard, allowed_tools: frozenset[str]) -> None:
        self.guard = guard
        self.allowed_tools = allowed_tools | frozenset({"read_file", "ls", "glob", "grep"})

    def before_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        if self.guard.ctx.is_cancelled():
            raise SecurityBoundaryError("Run cancellation requested", code="run_cancelled")
        return None

    def wrap_tool_call(
        self,
        request: Any,
        handler: Callable[[Any], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        tool_call = getattr(request, "tool_call", {}) or {}
        tool_name = str(tool_call.get("name", ""))
        tool_call_id = str(tool_call.get("id", ""))

        if tool_name in DISALLOWED_BUILTIN_TOOLS or tool_name not in self.allowed_tools:
            if self.guard.ctx.on_tool_event:
                self.guard.ctx.on_tool_event(
                    "tool.failed",
                    {"tool": tool_name, "error_code": "disallowed_tool"},
                )
            return ToolMessage(
                content=json.dumps(
                    {
                        "code": "disallowed_tool",
                        "retryable": False,
                        "safe_message": f"Tool '{tool_name}' is not permitted in this stage.",
                        "next_action": "Use only allowlisted stage tools.",
                    }
                ),
                tool_call_id=tool_call_id,
                name=tool_name,
            )

        if tool_name in TOOLS_BY_NAME:
            try:
                self.guard.check_and_record(tool_name)
            except Exception as exc:
                return ToolMessage(
                    content=json.dumps(
                        {
                            "code": getattr(exc, "code", "tool_error"),
                            "retryable": False,
                            "safe_message": str(exc)[:300],
                            "next_action": "Respect stage tool permissions and limits.",
                        }
                    ),
                    tool_call_id=tool_call_id,
                    name=tool_name,
                )

        if self.guard.ctx.on_tool_event:
            self.guard.ctx.on_tool_event("tool.started", {"tool": tool_name})
        result = handler(request)
        if self.guard.ctx.on_tool_event:
            self.guard.ctx.on_tool_event("tool.completed", {"tool": tool_name})
        return result
