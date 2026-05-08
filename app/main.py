import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Base, engine, get_session
from app.evals.harness import run_eval
from app.models import EvalRun, Job, PromptRewrite
from app.schemas import ErrorResponse
from app.services.logging_service import fetch_trace
from app.services.meta_loop import decide_prompt_rewrite, propose_prompt_rewrite, run_targeted_reeval
from app.services.orchestrator import Orchestrator


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Mega AI", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


class QueryRequest(BaseModel):
    query: str


class RewriteDecisionRequest(BaseModel):
    rewrite_id: str
    decision: str
    note: str | None = None


@app.post("/v1/query/stream")
async def submit_query_stream(req: QueryRequest, session: AsyncSession = Depends(get_session)):
    if not req.query.strip():
        return JSONResponse(status_code=400, content=ErrorResponse.build("INVALID_QUERY", "Query must not be empty."))

    job = Job(query=req.query, status="running")
    session.add(job)
    await session.commit()
    await session.refresh(job)

    queue: asyncio.Queue[dict] = asyncio.Queue()

    async def callback(event: dict):
        await queue.put(event)
        if event.get("type") == "agent":
            text = json.dumps(event.get("data", {}), default=str)
            for token in text.split():
                await queue.put({"type": "token", "agent_id": event.get("agent_id"), "token": token})

    async def run_job():
        try:
            orchestrator = Orchestrator(session, job.id, req.query)
            output = await orchestrator.run(callback)
            job.final_answer = output["result"]["final_answer"]
            job.status = "completed"
            await session.commit()
            await queue.put({"type": "done", "job_id": job.id})
        except Exception as exc:  # noqa: BLE001
            job.status = "failed"
            job.error_code = "JOB_FAILED"
            job.error_message = str(exc)
            await session.commit()
            await queue.put({"type": "error", "error": ErrorResponse.build("JOB_FAILED", str(exc), job.id)})

    async def event_generator():
        task = asyncio.create_task(run_job())
        while True:
            event = await queue.get()
            yield f"data: {json.dumps({**event, 'job_id': job.id}, default=str)}\n\n"
            if event["type"] in {"done", "error"}:
                break
        await task

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/v1/jobs/{job_id}/trace")
async def get_execution_trace(job_id: str, session: AsyncSession = Depends(get_session)):
    job = await session.get(Job, job_id)
    if not job:
        return JSONResponse(status_code=404, content=ErrorResponse.build("JOB_NOT_FOUND", "Job not found.", job_id))
    trace = await fetch_trace(session, job_id)
    return {"job_id": job_id, "status": job.status, "trace": trace}


@app.get("/v1/evals/latest")
async def get_latest_eval_summary(session: AsyncSession = Depends(get_session)):
    latest = (await session.execute(select(EvalRun).order_by(EvalRun.created_at.desc()))).scalars().first()
    if latest is None or not latest.summary:
        eval_id = await run_eval(session)
        await propose_prompt_rewrite(session, eval_id)
        latest = await session.get(EvalRun, eval_id)
    return {"eval_run_id": latest.id, "summary": latest.summary}


@app.post("/v1/prompts/rewrite/decision")
async def submit_prompt_decision(req: RewriteDecisionRequest, session: AsyncSession = Depends(get_session)):
    if not req.rewrite_id.strip():
        return JSONResponse(
            status_code=400,
            content=ErrorResponse.build("INVALID_REWRITE_ID", "rewrite_id must not be empty."),
        )
    if req.decision not in {"approve", "reject"}:
        return JSONResponse(status_code=400, content=ErrorResponse.build("INVALID_DECISION", "Use approve or reject."))
    out = await decide_prompt_rewrite(session, req.rewrite_id, req.decision, req.note)
    if not out["ok"]:
        return JSONResponse(status_code=404, content=ErrorResponse.build("REWRITE_NOT_FOUND", out["message"]))
    return {"rewrite_id": req.rewrite_id, "status": out["status"]}


@app.post("/v1/evals/reeval-failed")
async def trigger_targeted_reeval(session: AsyncSession = Depends(get_session)):
    out = await run_targeted_reeval(session)
    if not out["ok"]:
        return JSONResponse(status_code=400, content=ErrorResponse.build("NO_APPROVED_REWRITE", out["message"]))
    await propose_prompt_rewrite(session, out["eval_run_id"])
    return out
