from app.tools.base import Tool


class WebSearchStubTool(Tool):
    name = "web_search_stub"

    async def run(self, tool_input: dict) -> dict:
        query = tool_input.get("query", "").strip()
        if not query:
            return {"status": "malformed_input", "error": "query is required", "data": []}
        if "timeout" in query.lower():
            return {"status": "timeout", "error": "upstream timeout", "data": []}
        results = [
            {"title": "Internal KB A", "url": "https://example.com/a", "relevance": 0.81},
            {"title": "Internal KB B", "url": "https://example.com/b", "relevance": 0.74},
        ]
        return {"status": "ok", "error": None, "data": results}
