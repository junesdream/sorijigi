# Observability

What is recorded about a run, where to see it, and how to find out why a run did what it did.
Tracing is on in the live service (project `music-rights-agent-live`) and off by default
locally; the usage numbers in the app work without it.

## What is recorded where

| Where | What | Source | Needs |
|---|---|---|---|
| LangSmith | Every graph node, model call and tool call (`search_policy`) with input, output, tokens, latency and cost | LangChain/LangGraph tracing | `LANGSMITH_*` |
| `NodeUsage` in the graph state | Per node: `tokens_in`, `tokens_out`, `cost_usd`, `duration_s` | `graph/usage.py` (callback on the model calls) | nothing |
| Run screen and report | Cost and duration per step, total cost, `cost_complete` flag | SSE events (`api/events.py`) and `GET /runs/{id}` (`api/run_view.py`) | nothing |
| `runs` table (SQLite) | `status`, `total_cost_usd` per run; the daily budget sums it | `storage/runs.py`, written whenever a stream ends | nothing |
| Server log | Stopped or failed checks (warning), unexpected errors with traceback, a run that failed while streaming, an open `ACCESS_CODE` at startup | `logging` in `graph/agent.py`, `api/streaming.py`, `api/security.py` | nothing |
| Eval script `--verbose` | Per check the full finding and every `search_policy` call (the agent's query, the chunks and their relevance) | `evals/run_cases.py` | nothing |

Notes:

- `cost_usd` is the `cost` OpenRouter returns in the response `usage`; it is never estimated. A
  node with a call that returned no cost has `cost_usd = None`, and the run is marked
  `cost_complete = false`.
- `NodeUsage` comes from a callback, not from LangSmith, so the numbers in the app and the
  budget do not depend on tracing and are the same with it on or off.
- `--verbose` belongs to `evals/run_cases.py` (run from `backend/`). The `music-rights-agent` CLI
  has no such flag; it prints the report and the `thread_id`.

## Enabling LangSmith

Live: the three variables are set on Railway (verified on 2026-12-01 with a real trace in the
`music-rights-agent-live` project). Local: off by default; to turn it on, set them in
`backend/.env` (template: `backend/.env.example`):

| Variable | Value | Note |
|---|---|---|
| `LANGSMITH_TRACING` | `true` | Locally unset or `false` sends nothing (default); tests force `false`. Live: `true`. |
| `LANGSMITH_API_KEY` | your key | Secret; never commit it. |
| `LANGSMITH_PROJECT` | `music-rights-agent` (local) / `music-rights-agent-live` (live) | Keeps development runs apart from live ones. |

`config.py` copies the `LANGSMITH_*` entries of `.env` into `os.environ` when it is imported,
because LangChain reads the environment and `Settings` reads the file only. A variable that is
already set in the shell or on the host wins over the file.

![A run in LangSmith: graph nodes, model calls and the search_policy tool call](../images/langsmith-trace.png)

## Debugging a run

1. **Get the run.** The run screen shows the steps; `GET /runs/{id}` returns `usage`, the report
   and `cost_complete`. In the CLI the `thread_id` is printed at the end.
2. **Find the step that cost or took too much.** Compare `duration_s` and `cost_usd` per step.
   A step with `cost_usd = null` had a model call without a reported cost (error or timeout).
3. **A check with `error` in the report** (stopped by a call, search or time limit, failed, or not
   run because of the cost budget): the report only says the exception type and a fixed text.
   The cause is in the server log: `Check <name>: ...` (warning, limits) or `Check <name> failed`
   with the full traceback and exception text (error).
4. **Open the trace** (tracing on): in LangSmith, project as above, filter by `tool` to see the
   `search_policy` calls, their query and the chunks returned. Wrong verdict with the right
   chunks = a model problem; wrong or missing chunks = a retrieval problem.
5. **Reproduce without the UI:** `uv run python evals/run_cases.py --case <id> --verbose`.

## Limits

- Traces exist only for runs made while tracing was on (live: since it was enabled; local: only
  when switched on); other runs can be inspected only through the state, the report and the log.
- The log has no run id on every line and no central collection; on Railway it is the service log.
- LangSmith shows its own token and cost figures; they can differ from `NodeUsage`, which is what
  the budget uses.
- What a trace contains and how long it is kept: [security.md](security.md).
