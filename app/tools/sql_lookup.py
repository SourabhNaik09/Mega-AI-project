from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.tools.base import Tool


class StructuredDataLookupTool(Tool):
    name = "sql_lookup"

    def __init__(self, session: AsyncSession):
        self.session = session

    def _nl_to_sql(self, question: str) -> str:
        q = question.lower()
        if "latest eval" in q:
            return "SELECT id, created_at, summary FROM eval_runs ORDER BY created_at DESC LIMIT 1"
        if "pending rewrite" in q:
            return "SELECT id, status, target_prompt_key FROM prompt_rewrites WHERE status = 'pending'"
        return ""

    async def run(self, tool_input: dict) -> dict:
        question = tool_input.get("question", "").strip()
        if not question:
            return {"status": "malformed_input", "error": "question is required", "data": []}
        sql = self._nl_to_sql(question)
        if not sql:
            return {"status": "empty", "error": "no sql mapping found", "data": []}
        rows = (await self.session.execute(text(sql))).mappings().all()
        return {"status": "ok", "error": None, "data": [dict(r) for r in rows], "sql": sql}
