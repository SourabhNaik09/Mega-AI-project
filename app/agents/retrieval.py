from app.agents.base import Agent


class RetrievalAugmentedAgent(Agent):
    agent_id = "retrieval"
    max_budget_tokens = 1800

    async def run(self, payload: dict) -> dict:
        query = payload["query"]
        chunks = [
            {"chunk_id": "c1", "text": f"Background on {query}", "source": "kb://doc-a"},
            {"chunk_id": "c2", "text": f"Counterpoint and constraints for {query}", "source": "kb://doc-b"},
            {"chunk_id": "c3", "text": f"Implementation detail for {query}", "source": "kb://doc-c"},
        ]
        reasoning = [
            {"step": 1, "uses": ["c1", "c2"], "result": "Combined premises"},
            {"step": 2, "uses": ["c2", "c3"], "result": "Resolved into implementable recommendation"},
        ]
        answer = f"Multi-hop grounded answer for '{query}' based on c1+c2 and c2+c3."
        citations = [
            {"sentence": "Multi-hop grounded answer", "chunks": ["c1", "c2", "c3"]},
        ]
        self._consume(answer + str(reasoning))
        return {"answer": answer, "retrieved_chunks": chunks, "reasoning": reasoning, "citations": citations}
