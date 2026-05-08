from app.agents.base import Agent


class CritiqueAgent(Agent):
    agent_id = "critique"
    max_budget_tokens = 1200

    async def run(self, payload: dict) -> dict:
        answer = payload.get("candidate_answer", "")
        claims = [{"claim": c.strip(), "span": c.strip(), "confidence": 0.72, "disagree": False} for c in answer.split(".") if c.strip()]
        if "always" in answer.lower():
            claims.append(
                {
                    "claim": "absolute statement flagged",
                    "span": "always",
                    "confidence": 0.21,
                    "disagree": True,
                    "reason": "Overconfident wording",
                }
            )
        self._consume(str(claims))
        return {"claim_reviews": claims}
