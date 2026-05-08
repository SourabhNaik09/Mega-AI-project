# Mega AI

Real-time multi-agent LLM orchestration and evaluation system (FastAPI + Postgres + Docker).

## Stack
- Python, FastAPI, async SQLAlchemy, PostgreSQL
- Multi-agent orchestration with shared context and explicit tool contracts
- SSE streaming for token/activity/budget updates
- Docker Compose services: API, worker, DB, Adminer

## Quickstart (under 5 minutes)
1. Ensure Docker Desktop is running.
2. Create a `.env` file from `.env.example` and set values for your environment.
3. From repo root run:
   - `docker compose up --build`
4. API is available at `http://localhost:8000`.
5. Adminer (log query UI) is at `http://localhost:8080`.

## Reviewer quick verification
- Run `python scripts/smoke_check.py` while the stack is up.
- The script exercises all five required endpoints and prints PASS/FAIL with details.
- It validates SSE flow (`routing`, `context_budget`, `done`) and basic error payload shape checks.

## Endpoints (exactly five)
1. `POST /v1/query/stream`
   - Streams SSE events: active agent, `tool_in_flight` status, token chunks, context budget snapshots, and job completion.
2. `GET /v1/jobs/{job_id}/trace`
   - Returns full ordered execution trace for a completed or failed job.
3. `GET /v1/evals/latest`
   - Returns latest eval summary grouped by category and scoring dimensions.
4. `POST /v1/prompts/rewrite/decision`
   - Human approval/rejection for pending prompt rewrite.
5. `POST /v1/evals/reeval-failed`
   - Runs targeted re-eval on previously failed cases using latest approved prompts.

Error responses include:
- `error_code` (machine-readable)
- `message` (human-readable)
- `job_id` (when applicable)

## Agent decision boundaries
- **Orchestrator**: runtime routing decisions, dependency mediation, tool retries/fallbacks, and policy logging.
- **Decomposition agent**: creates typed sub-task DAG and dependencies.
- **Retrieval agent**: performs multi-hop reasoning over at least two chunks and emits citation map.
- **Critique agent**: per-claim scoring and disagreement spans.
- **Synthesis agent**: merges outputs, resolves contradictions, emits sentence-level provenance.
- **Compression agent**: automatically compresses timeline when budget exceeds threshold while preserving structured artifacts.

## Tooling and failure contracts
- `web_search_stub`: timeout, malformed input, empty, success.
- `python_sandbox`: malformed input, rejected unsafe snippet, success with stdout/stderr/exit code.
- `sql_lookup`: malformed input, empty mapping, success with SQL + rows.
- `self_reflection`: malformed input, empty contradictions, success contradictions list.

Each tool call is logged with input/output/latency/retry/accepted.

## Evaluation
- 15 cases total:
  - 5 baseline
  - 5 ambiguous
  - 5 adversarial (prompt injection, wrong premise, contradiction forcing)
- Dimensions (numeric + justification string):
  - correctness
  - citation accuracy
  - contradiction resolution quality
  - tool efficiency
  - context budget compliance
  - critique/final agreement
- Eval storage includes prompt trace, tool trace, outputs, and scores for reproducible diffs.
- Every run summary includes a `diff` object against the base run (previous full run, or source run for targeted re-evals), with:
  - per-dimension aggregate deltas
  - per-case per-dimension deltas

## Self-improving loop
- Meta-loop identifies worst scoring dimension.
- Proposes prompt rewrite with structured diff and justification.
- Stores proposal as pending; does not auto-apply.
- Human approval endpoint applies rewrite.
- Targeted re-eval endpoint reruns failed cases and stores delta-ready run data.
- Targeted re-eval response includes explicit `delta` for auditability.

## AI collaboration attestation
- AI assistant was used to scaffold architecture, generate service boundaries, and draft implementation.
- Manual validation and iterative correction are still required before production use.

## Known limitations
- LLM internals are represented with deterministic heuristics instead of a live model adapter.
- Sandbox is intentionally minimal and not secure enough for untrusted code in production.
- Retrieval is stubbed rather than backed by a full vector index.
- Token counting is approximate; replace with model-specific tokenizer in production.

## What I would build next
- Replace heuristics with pluggable real LLM backends and robust prompt registry/versioning.
- Add signed audit log pipeline and immutable trace snapshots.
- Add true vector retrieval and chunk attribution scoring.
- Add benchmark dashboards and regression gates in CI.
