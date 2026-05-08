from app.schemas import ContextBudget, SharedContext
from app.services.utils import rough_token_count


class CompressionAgent:
    @staticmethod
    def compress_timeline(timeline: list[dict]) -> list[dict]:
        keep = []
        for item in timeline:
            if item.get("type") in {"tool_output", "score", "citation"}:
                keep.append(item)
            else:
                keep.append({"type": item.get("type", "summary"), "content": str(item.get("content", ""))[:160]})
        return keep


class ContextBudgetManager:
    def __init__(self, shared_context: SharedContext):
        self.shared_context = shared_context

    def declare_budget(self, agent_id: str, max_tokens: int) -> None:
        self.shared_context.budgets[agent_id] = ContextBudget(max_tokens=max_tokens)

    def check_remaining(self, agent_id: str) -> int:
        return self.shared_context.budgets[agent_id].remaining

    def consume(self, agent_id: str, text: str) -> None:
        budget = self.shared_context.budgets[agent_id]
        budget.used_tokens += rough_token_count(text)
        if budget.used_tokens > budget.max_tokens:
            self.shared_context.timeline = CompressionAgent.compress_timeline(self.shared_context.timeline)
            budget.used_tokens = rough_token_count(str(self.shared_context.timeline))
            if budget.used_tokens > budget.max_tokens:
                budget.violations.append(
                    {"type": "context_overflow", "used": budget.used_tokens, "max": budget.max_tokens}
                )
