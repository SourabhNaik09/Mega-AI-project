import io
from contextlib import redirect_stdout

from app.tools.base import Tool


class CodeExecutionSandboxTool(Tool):
    name = "python_sandbox"

    async def run(self, tool_input: dict) -> dict:
        code = tool_input.get("code", "")
        if not code:
            return {"status": "malformed_input", "error": "code is required", "data": {}}
        if "import os" in code or "__" in code:
            return {"status": "rejected", "error": "unsafe snippet", "data": {}}
        out = io.StringIO()
        try:
            with redirect_stdout(out):
                exec(code, {"__builtins__": {"print": print, "range": range}}, {})
            return {"status": "ok", "error": None, "data": {"stdout": out.getvalue(), "stderr": "", "exit_code": 0}}
        except Exception as exc:  # noqa: BLE001
            return {"status": "ok", "error": None, "data": {"stdout": out.getvalue(), "stderr": str(exc), "exit_code": 1}}
