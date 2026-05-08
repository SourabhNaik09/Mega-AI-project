# Mega AI Architecture

```text
Client
  |  (SSE: tokens, agent activity, budgets)
  v
FastAPI API Service
  |- POST /v1/query/stream
  |- GET  /v1/jobs/{job_id}/trace
  |- GET  /v1/evals/latest
  |- POST /v1/prompts/rewrite/decision
  |- POST /v1/evals/reeval-failed
  |
  v
Orchestrator
  |- Dynamic routing + justification
  |- Shared context object
  |- Context budget manager + compression agent
  |- Tool retry/fallback handling
  v
Agents (mediated only by orchestrator)
  |- Decomposition -> DAG tasks
  |- Retrieval -> multi-hop + chunk citations
  |- Critique -> per-claim confidence and span disagreement
  |- Synthesis -> contradiction resolution + provenance map
  |
  v
PostgreSQL
  |- jobs
  |- event_logs (trace reconstruction)
  |- eval_runs + eval_case_results
  |- prompt_rewrites

Background Worker
  |- Polls queued jobs
  |- Executes orchestrator asynchronously

Adminer (log query interface)
  |- Read/inspect DB logs and traces
```
