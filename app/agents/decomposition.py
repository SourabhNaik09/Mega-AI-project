from app.agents.base import Agent


class DecompositionAgent(Agent):
    agent_id = "decomposition"
    max_budget_tokens = 1400

    async def run(self, payload: dict) -> dict:
        query = payload["query"]
        tasks = [
            {"id": "t1", "type": "retrieve", "depends_on": [], "instruction": f"Find evidence for: {query}"},
            {"id": "t2", "type": "critique", "depends_on": ["t1"], "instruction": "Review retrieved claims"},
            {"id": "t3", "type": "synthesize", "depends_on": ["t1", "t2"], "instruction": "Compose grounded answer"},
        ]
        graph = {"nodes": tasks, "edges": [("t1", "t2"), ("t1", "t3"), ("t2", "t3")]}
        self._consume(str(graph))
        return {"tasks": tasks, "dependency_graph": graph}
