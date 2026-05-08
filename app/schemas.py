from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ContextBudget:
    max_tokens: int
    used_tokens: int = 0
    violations: list[dict[str, Any]] = field(default_factory=list)

    @property
    def remaining(self) -> int:
        return max(self.max_tokens - self.used_tokens, 0)


@dataclass
class SharedContext:
    job_id: str
    query: str
    timeline: list[dict[str, Any]] = field(default_factory=list)
    artifacts: dict[str, Any] = field(default_factory=dict)
    citations: list[dict[str, Any]] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    tool_history: list[dict[str, Any]] = field(default_factory=list)
    budgets: dict[str, ContextBudget] = field(default_factory=dict)


class ErrorResponse(dict):
    @staticmethod
    def build(code: str, message: str, job_id: str | None = None) -> dict[str, Any]:
        return {"error_code": code, "message": message, "job_id": job_id}
