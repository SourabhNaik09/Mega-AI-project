import json
import sys
from typing import Any

import httpx


BASE_URL = "http://localhost:8000"


def _print_result(name: str, ok: bool, detail: str) -> bool:
    state = "PASS" if ok else "FAIL"
    print(f"[{state}] {name}: {detail}")
    return ok


def _has_error_shape(payload: Any) -> bool:
    return isinstance(payload, dict) and "error_code" in payload and "message" in payload


def main() -> int:
    passed = True
    job_id = None

    with httpx.Client(timeout=30.0) as client:
        # 1) POST /v1/query/stream (SSE)
        try:
            with client.stream("POST", f"{BASE_URL}/v1/query/stream", json={"query": "Explain SSE briefly"}) as resp:
                if resp.status_code != 200:
                    passed &= _print_result(
                        "POST /v1/query/stream", False, f"expected 200, got {resp.status_code}"
                    )
                else:
                    saw_routing = False
                    saw_budget = False
                    saw_done = False
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data = json.loads(line[6:])
                        if data.get("type") == "routing":
                            saw_routing = True
                        if data.get("type") == "context_budget":
                            saw_budget = True
                        if data.get("type") == "done":
                            saw_done = True
                            job_id = data.get("job_id")
                            break
                    passed &= _print_result(
                        "POST /v1/query/stream",
                        bool(job_id and saw_routing and saw_budget and saw_done),
                        f"job_id={job_id}, routing={saw_routing}, budget={saw_budget}, done={saw_done}",
                    )
        except Exception as exc:  # noqa: BLE001
            passed &= _print_result("POST /v1/query/stream", False, str(exc))

        # 2) GET /v1/jobs/{job_id}/trace
        if job_id:
            try:
                trace_resp = client.get(f"{BASE_URL}/v1/jobs/{job_id}/trace")
                trace_json = trace_resp.json()
                ok = (
                    trace_resp.status_code == 200
                    and isinstance(trace_json.get("trace"), list)
                    and len(trace_json.get("trace", [])) > 0
                )
                passed &= _print_result("GET /v1/jobs/{job_id}/trace", ok, f"events={len(trace_json.get('trace', []))}")
            except Exception as exc:  # noqa: BLE001
                passed &= _print_result("GET /v1/jobs/{job_id}/trace", False, str(exc))
        else:
            passed &= _print_result("GET /v1/jobs/{job_id}/trace", False, "skipped because no job_id from stream")

        # 3) GET /v1/evals/latest
        try:
            eval_resp = client.get(f"{BASE_URL}/v1/evals/latest")
            eval_json = eval_resp.json()
            ok = eval_resp.status_code == 200 and "eval_run_id" in eval_json and "summary" in eval_json
            passed &= _print_result("GET /v1/evals/latest", ok, f"status={eval_resp.status_code}")
        except Exception as exc:  # noqa: BLE001
            passed &= _print_result("GET /v1/evals/latest", False, str(exc))

        # 4) POST /v1/prompts/rewrite/decision (negative path)
        try:
            rewrite_resp = client.post(
                f"{BASE_URL}/v1/prompts/rewrite/decision",
                json={"rewrite_id": "non-existent", "decision": "approve"},
            )
            rewrite_json = rewrite_resp.json()
            ok = rewrite_resp.status_code in {400, 404} and _has_error_shape(rewrite_json)
            passed &= _print_result(
                "POST /v1/prompts/rewrite/decision",
                ok,
                f"status={rewrite_resp.status_code}, error_shape={_has_error_shape(rewrite_json)}",
            )
        except Exception as exc:  # noqa: BLE001
            passed &= _print_result("POST /v1/prompts/rewrite/decision", False, str(exc))

        # 5) POST /v1/evals/reeval-failed (may return success or expected error)
        try:
            reeval_resp = client.post(f"{BASE_URL}/v1/evals/reeval-failed")
            reeval_json = reeval_resp.json()
            ok = (reeval_resp.status_code == 200 and "ok" in reeval_json) or (
                reeval_resp.status_code == 400 and _has_error_shape(reeval_json)
            )
            passed &= _print_result("POST /v1/evals/reeval-failed", ok, f"status={reeval_resp.status_code}")
        except Exception as exc:  # noqa: BLE001
            passed &= _print_result("POST /v1/evals/reeval-failed", False, str(exc))

    print("\nSmoke check:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
