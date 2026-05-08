import time
from abc import ABC, abstractmethod


class Tool(ABC):
    name: str

    @abstractmethod
    async def run(self, tool_input: dict) -> dict:
        raise NotImplementedError

    async def invoke(self, tool_input: dict) -> dict:
        started = time.perf_counter()
        try:
            output = await self.run(tool_input)
        except Exception as exc:  # noqa: BLE001
            output = {"status": "malformed_input", "error": str(exc), "data": None}
        output["latency_ms"] = int((time.perf_counter() - started) * 1000)
        return output
