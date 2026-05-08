from app.schemas import SharedContext
from app.tools.base import Tool


class SelfReflectionTool(Tool):
    name = "self_reflection"

    def __init__(self, context: SharedContext):
        self.context = context

    async def run(self, tool_input: dict) -> dict:
        if "scope" not in tool_input:
            return {"status": "malformed_input", "error": "scope is required", "data": []}
        outputs = [t for t in self.context.timeline if t.get("type") == "agent_output"]
        contradictions = []
        for i in range(len(outputs)):
            for j in range(i + 1, len(outputs)):
                if outputs[i].get("agent_id") != outputs[j].get("agent_id") and outputs[i].get("content") == outputs[j].get("content"):
                    continue
                if "not" in str(outputs[i].get("content", "")).lower() and str(outputs[i].get("content", "")).replace("not ", "") in str(
                    outputs[j].get("content", "")
                ):
                    contradictions.append({"left": outputs[i], "right": outputs[j]})
        if not contradictions:
            return {"status": "empty", "error": None, "data": []}
        return {"status": "ok", "error": None, "data": contradictions}
