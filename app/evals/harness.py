from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evals.scoring import score_case
from app.evals.testcases import TEST_CASES
from app.models import EvalCaseResult, EvalRun, Job
from app.services.orchestrator import Orchestrator


def _json_safe(value):
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:  # noqa: BLE001
            return str(value)
    return value


async def _build_eval_diff(session: AsyncSession, base_run_id: str, new_run_id: str) -> dict:
    base_rows = (
        await session.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == base_run_id))
    ).scalars()
    new_rows = (
        await session.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == new_run_id))
    ).scalars()
    base_by_case = {row.case_id: row for row in base_rows}
    new_by_case = {row.case_id: row for row in new_rows}

    case_deltas = []
    by_dimension: dict[str, list[float]] = {}
    for case_id, new_row in new_by_case.items():
        base_row = base_by_case.get(case_id)
        if base_row is None:
            continue
        per_dim = {}
        for dim, new_val in new_row.scores.items():
            old_score = base_row.scores.get(dim, {}).get("score", 0.0)
            delta = round(new_val.get("score", 0.0) - old_score, 3)
            per_dim[dim] = delta
            by_dimension.setdefault(dim, []).append(delta)
        case_deltas.append({"case_id": case_id, "delta_by_dimension": per_dim})

    return {
        "base_run_id": base_run_id,
        "new_run_id": new_run_id,
        "delta_by_dimension": {
            dim: round(sum(values) / len(values), 3) if values else 0.0 for dim, values in by_dimension.items()
        },
        "case_deltas": case_deltas,
    }


async def run_eval(session: AsyncSession, only_failed_from_run_id: str | None = None) -> str:
    previous_full_run = None
    if not only_failed_from_run_id:
        previous_full_run = (await session.execute(select(EvalRun).order_by(EvalRun.created_at.desc()))).scalars().first()

    cases = TEST_CASES
    if only_failed_from_run_id:
        rows = (
            await session.execute(select(EvalCaseResult).where(EvalCaseResult.eval_run_id == only_failed_from_run_id))
        ).scalars()
        failed = {r.case_id for r in rows if any(v["score"] < 1.0 for v in r.scores.values())}
        cases = [c for c in TEST_CASES if c["id"] in failed]

    eval_run = EvalRun(summary={})
    session.add(eval_run)
    await session.commit()
    await session.refresh(eval_run)

    by_category = {"baseline": 0.0, "ambiguous": 0.0, "adversarial": 0.0}
    dimension_totals = {}

    for case in cases:
        eval_job_id = f"eval-{eval_run.id}-{case['id']}"
        eval_job = Job(id=eval_job_id, query=case["query"], status="running")
        session.add(eval_job)
        await session.commit()

        orch = Orchestrator(session, job_id=eval_job_id, query=case["query"])
        output = await orch.run(lambda _: _async_noop())
        eval_job.status = "completed"
        eval_job.final_answer = output["result"]["final_answer"]
        await session.commit()
        scores = score_case(case, output)
        for dim, val in scores.items():
            dimension_totals.setdefault(dim, []).append(val["score"])
        by_category[case["category"]] += sum(v["score"] for v in scores.values()) / len(scores)
        row = EvalCaseResult(
            eval_run_id=eval_run.id,
            case_id=case["id"],
            category=case["category"],
            prompt_trace={"query": case["query"]},
            tool_trace={"tool_history": _json_safe(output["context"].tool_history)},
            scores=scores,
            output=_json_safe(output["result"]),
        )
        session.add(row)
        await session.commit()

    denom = max(len(cases), 1)
    summary = {
        "cases_run": len(cases),
        "by_category": {k: round(v / denom, 3) for k, v in by_category.items()},
        "by_dimension": {k: round(sum(v) / len(v), 3) for k, v in dimension_totals.items()},
    }
    diff_base_run_id = only_failed_from_run_id or (previous_full_run.id if previous_full_run else None)
    if diff_base_run_id:
        summary["diff"] = await _build_eval_diff(session, diff_base_run_id, eval_run.id)
    eval_run.summary = summary
    await session.commit()
    return eval_run.id


async def _async_noop() -> None:
    return None
