import asyncio

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Job
from app.services.orchestrator import Orchestrator


async def process_jobs() -> None:
    while True:
        async with SessionLocal() as session:
            job = (await session.execute(select(Job).where(Job.status == "queued").order_by(Job.created_at))).scalars().first()
            if job:
                job.status = "running"
                await session.commit()
                try:
                    orch = Orchestrator(session, job.id, job.query)
                    out = await orch.run(lambda _: _async_noop())
                    job.final_answer = out["result"]["final_answer"]
                    job.status = "completed"
                except Exception as exc:  # noqa: BLE001
                    job.status = "failed"
                    job.error_code = "WORKER_JOB_FAILED"
                    job.error_message = str(exc)
                await session.commit()
        await asyncio.sleep(settings.worker_poll_interval_seconds)


async def _async_noop() -> None:
    return None


if __name__ == "__main__":
    asyncio.run(process_jobs())
