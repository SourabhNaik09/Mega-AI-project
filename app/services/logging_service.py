from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EventLog
from app.services.utils import stable_hash


def _json_safe(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, tuple):
        return [_json_safe(v) for v in value]
    return value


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
    payload_safe = _json_safe(payload)
    row = EventLog(
        job_id=job_id,
        timestamp=datetime.utcnow(),
        agent_id=agent_id,
        event_type=event_type,
        input_hash=stable_hash(payload_safe.get("input", "")),
        output_hash=stable_hash(payload_safe.get("output", "")),
        latency_ms=latency_ms,
        token_count=token_count,
        policy_violations=policy_violations or {},
        payload=payload_safe,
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
