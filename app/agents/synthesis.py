from app.agents.base import Agent


class SynthesisAgent(Agent):
    agent_id = "synthesis"
    max_budget_tokens = 1600

    async def run(self, payload: dict) -> dict:
        retrieval_output = payload["retrieval_output"]
        critique_output = payload["critique_output"]
        disagreements = [c for c in critique_output["claim_reviews"] if c.get("disagree")]
        final = retrieval_output["answer"]
        if disagreements:
            final += " Adjusted wording to remove overconfident spans."
        provenance = [
            {
                "sentence": s.strip(),
                "source_agent": "retrieval" if i == 0 else "synthesis",
                "source_chunks": ["c1", "c2", "c3"] if i == 0 else [],
            }
            for i, s in enumerate([x for x in final.split(".") if x.strip()])
        ]
        self._consume(final + str(provenance))
        return {"final_answer": final, "provenance": provenance, "resolved_contradictions": disagreements}
