from abc import ABC, abstractmethod

from app.context_budget import ContextBudgetManager
from app.schemas import SharedContext


class Agent(ABC):
    agent_id: str
    max_budget_tokens: int

    def __init__(self, context: SharedContext, budget_manager: ContextBudgetManager):
        self.context = context
        self.budget_manager = budget_manager
        self.budget_manager.declare_budget(self.agent_id, self.max_budget_tokens)

    @abstractmethod
    async def run(self, payload: dict) -> dict:
        raise NotImplementedError

    def _consume(self, text: str) -> None:
        self.budget_manager.consume(self.agent_id, text)
