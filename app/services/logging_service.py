from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EventLog
from app.services.utils import stable_hash


async def log_event(
    session: AsyncSession,
    *,
    job_id: str,
    agent_id: str,
    event_type: str,
    payload: dict,
    latency_ms: int | None = None,
    token_count: int | None = None,
    policy_violations: dict | None = None,
) -> None:
    row = EventLog(
        job_id=job_id,
        timestamp=datetime.utcnow(),
        agent_id=agent_id,
        event_type=event_type,
        input_hash=stable_hash(payload.get("input", "")),
        output_hash=stable_hash(payload.get("output", "")),
        latency_ms=latency_ms,
        token_count=token_count,
        policy_violations=policy_violations or {},
        payload=payload,
    )
    session.add(row)
    await session.commit()


async def fetch_trace(session: AsyncSession, job_id: str) -> list[dict]:
    rows = (await session.execute(select(EventLog).where(EventLog.job_id == job_id).order_by(EventLog.id))).scalars()
    return [
        {
            "timestamp": r.timestamp.isoformat(),
            "agent_id": r.agent_id,
            "event_type": r.event_type,
            "input_hash": r.input_hash,
            "output_hash": r.output_hash,
            "latency_ms": r.latency_ms,
            "token_count": r.token_count,
            "policy_violations": r.policy_violations,
            "payload": r.payload,
        }
        for r in rows
    ]
