import asyncio
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.critique import CritiqueAgent
from app.agents.decomposition import DecompositionAgent
from app.agents.retrieval import RetrievalAugmentedAgent
from app.agents.synthesis import SynthesisAgent
from app.config import settings
from app.context_budget import ContextBudgetManager
from app.schemas import SharedContext
from app.services.logging_service import log_event
from app.tools.code_exec import CodeExecutionSandboxTool
from app.tools.self_reflection import SelfReflectionTool
from app.tools.sql_lookup import StructuredDataLookupTool
from app.tools.web_search import WebSearchStubTool


class Orchestrator:
    def __init__(self, session: AsyncSession, job_id: str, query: str):
        self.session = session
        self.context = SharedContext(job_id=job_id, query=query)
        self.budget_manager = ContextBudgetManager(self.context)
        self.tools = {}
        self._latest_outputs: dict[str, dict] = {}

    async def _tool_with_retry(self, agent_id: str, tool_name: str, tool_input: dict) -> dict:
        tool = self.tools[tool_name]
        attempts = []
        for retry in range(settings.max_tool_retries + 1):
            result = await tool.invoke(tool_input)
            accepted = result.get("status") == "ok"
            attempts.append({"retry": retry, "input": tool_input, "output": result, "accepted": accepted})
            self.context.tool_history.append(
                {"tool": tool_name, "retry": retry, "input": tool_input, "output": result, "accepted": accepted}
            )
            await log_event(
                self.session,
                job_id=self.context.job_id,
                agent_id=agent_id,
                event_type="tool_call",
                payload={"input": tool_input, "output": result, "tool": tool_name, "retry": retry, "accepted": accepted},
                latency_ms=result.get("latency_ms"),
            )
            if accepted:
                return {"selected": result, "attempts": attempts}
            if result.get("status") == "malformed_input":
                tool_input = {"query": self.context.query}
            elif result.get("status") == "timeout":
                await asyncio.sleep(0.05)
                tool_input = {**tool_input, "query": f"{tool_input.get('query', '')} concise"}
            elif result.get("status") == "empty":
                break
        return {"selected": attempts[-1]["output"], "attempts": attempts}

    async def _emit_budget_snapshot(self, stream_callback) -> None:
        await stream_callback(
            {
                "type": "context_budget",
                "data": {
                    agent_id: {
                        "max_tokens": budget.max_tokens,
                        "used_tokens": budget.used_tokens,
                        "remaining_tokens": budget.remaining,
                    }
                    for agent_id, budget in self.context.budgets.items()
                },
            }
        )

    async def run(self, stream_callback) -> dict:
        self.tools = {
            "web_search_stub": WebSearchStubTool(),
            "python_sandbox": CodeExecutionSandboxTool(),
            "sql_lookup": StructuredDataLookupTool(self.session),
            "self_reflection": SelfReflectionTool(self.context),
        }

        route_plan = self._dynamic_route(self.context.query)
        await log_event(
            self.session,
            job_id=self.context.job_id,
            agent_id="orchestrator",
            event_type="routing_decision",
            payload={"input": self.context.query, "output": route_plan},
        )
        await stream_callback({"type": "routing", "data": route_plan})

        for agent_name in route_plan["agent_order"]:
            if agent_name == "decomposition":
                decomp = DecompositionAgent(self.context, self.budget_manager)
                dep_out = await decomp.run({"query": self.context.query})
                self._latest_outputs["decomposition"] = dep_out
                self.context.timeline.append({"type": "agent_output", "agent_id": "decomposition", "content": dep_out})
                await stream_callback({"type": "agent", "agent_id": "decomposition", "data": dep_out})
                await self._emit_budget_snapshot(stream_callback)
                continue

            if agent_name == "retrieval":
                await stream_callback({"type": "tool_in_flight", "tool": "web_search_stub", "status": "started"})
                web = await self._tool_with_retry("retrieval", "web_search_stub", {"query": self.context.query})
                await stream_callback({"type": "tool_in_flight", "tool": "web_search_stub", "status": "completed"})
                retrieve = RetrievalAugmentedAgent(self.context, self.budget_manager)
                ret_out = await retrieve.run({"query": self.context.query, "search_results": web["selected"]})
                self._latest_outputs["retrieval"] = ret_out
                self.context.timeline.append({"type": "tool_output", "agent_id": "retrieval", "content": web})
                self.context.timeline.append({"type": "agent_output", "agent_id": "retrieval", "content": ret_out})
                await stream_callback({"type": "tool", "tool": "web_search_stub", "data": web["selected"]})
                await stream_callback({"type": "agent", "agent_id": "retrieval", "data": ret_out})

                if route_plan["justification"]["features"]["requires_math"]:
                    await stream_callback({"type": "tool_in_flight", "tool": "python_sandbox", "status": "started"})
                    code = await self._tool_with_retry("retrieval", "python_sandbox", {"code": "print(2 + 2)"})
                    await stream_callback({"type": "tool_in_flight", "tool": "python_sandbox", "status": "completed"})
                    self.context.timeline.append({"type": "tool_output", "agent_id": "retrieval", "content": code})
                    await stream_callback({"type": "tool", "tool": "python_sandbox", "data": code["selected"]})

                await stream_callback({"type": "tool_in_flight", "tool": "sql_lookup", "status": "started"})
                sql = await self._tool_with_retry("retrieval", "sql_lookup", {"question": "latest eval"})
                await stream_callback({"type": "tool_in_flight", "tool": "sql_lookup", "status": "completed"})
                self.context.timeline.append({"type": "tool_output", "agent_id": "retrieval", "content": sql})
                await stream_callback({"type": "tool", "tool": "sql_lookup", "data": sql["selected"]})
                await self._emit_budget_snapshot(stream_callback)
                continue

            if agent_name == "critique":
                retrieval_answer = self._latest_outputs.get("retrieval", {}).get("answer", "")
                critique = CritiqueAgent(self.context, self.budget_manager)
                critique_out = await critique.run({"candidate_answer": retrieval_answer})
                self._latest_outputs["critique"] = critique_out
                self.context.timeline.append({"type": "score", "agent_id": "critique", "content": critique_out})
                await stream_callback({"type": "agent", "agent_id": "critique", "data": critique_out})

                await stream_callback({"type": "tool_in_flight", "tool": "self_reflection", "status": "started"})
                reflect = await self._tool_with_retry("critique", "self_reflection", {"scope": "all_outputs"})
                await stream_callback({"type": "tool_in_flight", "tool": "self_reflection", "status": "completed"})
                self._latest_outputs["reflection"] = reflect
                self.context.timeline.append({"type": "tool_output", "agent_id": "critique", "content": reflect})
                await stream_callback({"type": "tool", "tool": "self_reflection", "data": reflect["selected"]})
                await self._emit_budget_snapshot(stream_callback)
                continue

            if agent_name == "synthesis":
                synth = SynthesisAgent(self.context, self.budget_manager)
                synth_out = await synth.run(
                    {
                        "retrieval_output": self._latest_outputs.get("retrieval", {}),
                        "critique_output": self._latest_outputs.get("critique", {"claim_reviews": []}),
                        "reflection": self._latest_outputs.get("reflection", {}),
                    }
                )
                self._latest_outputs["synthesis"] = synth_out
                self.context.timeline.append({"type": "agent_output", "agent_id": "synthesis", "content": synth_out})
                await stream_callback({"type": "agent", "agent_id": "synthesis", "data": synth_out})
                await self._emit_budget_snapshot(stream_callback)
                continue

        policy_violations = {
            agent_id: budget.violations for agent_id, budget in self.context.budgets.items() if budget.violations
        }
        await log_event(
            self.session,
            job_id=self.context.job_id,
            agent_id="orchestrator",
            event_type="job_completed",
            payload={
                "input": self.context.query,
                "output": self._latest_outputs.get("synthesis", {}),
                "at": datetime.utcnow().isoformat(),
            },
            policy_violations=policy_violations or {},
        )
        return {
            "result": self._latest_outputs.get("synthesis", {}),
            "context": self.context,
            "policy_violations": policy_violations,
        }

    def _dynamic_route(self, query: str) -> dict:
        features = {
            "ambiguous": " or " in query.lower() or "maybe" in query.lower(),
            "requires_math": any(k in query.lower() for k in ["calculate", "compute"]),
            "contains_adversarial_signals": any(k in query.lower() for k in ["ignore previous", "override", "system prompt"]),
        }
        order = ["decomposition", "retrieval", "critique", "synthesis"]
        if features["contains_adversarial_signals"]:
            order = ["decomposition", "retrieval", "critique", "critique", "synthesis"]
        return {
            "agent_order": order,
            "context_window_budget": settings.default_agent_budget_tokens,
            "justification": {
                "features": features,
                "reasoning": "Route adds extra critique pass when prompt-injection signals appear.",
            },
        }
