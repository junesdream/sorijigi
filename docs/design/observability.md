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
| Server log | Stopped or failed checks (warning), unexpected errors with traceback, a run that failed while streaming, a login switched off at startup (`AUTH_DISABLED` without `AUTH_SECRET`) | `logging` in `graph/agent.py`, `api/streaming.py`, `api/security.py` | nothing |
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

## Why a check takes so long

A local run with six platforms (run `7e3eb488`, 2026-12-04, `gpt-5-mini` through OpenRouter,
tracing on) took 377 s. The license check took 70 s and the SoundCloud check hit the 90 s limit.
The trace shows where the time went (model calls and `search_policy` calls of each check):

| Part of a check | Measured |
|---|---|
| First model call (it writes the search queries) | 4.2-12.7 s, 231-521 output tokens |
| `search_policy` calls (retrieval) | 0.8-2.4 s each, two per check; the limit of 6 was never near |
| Second model call (the structured `Finding`) | 14-62 s; 1,386-3,876 output tokens; 2,816 of the 3,876 were reasoning tokens in the SoundCloud one |
| Input size of that call | 3,061-4,668 tokens (5,590 in the repeated SoundCloud answer) |

- **Retrieval and prompt size are not the cause.** A search takes about a second. The time is the
  generation of the answer, roughly 50 output tokens a second; in the two SoundCloud answers that
  were read, reasoning tokens were most of the output (2,816 of 3,876 and 1,088 of 1,947). A run
  is the license check and six platform checks one after another (23-90 s each), which adds up to
  6 minutes.
- **SoundCloud, 90 s:** the first answer (57 s) was rejected by the schema because
  `monetization_conditions[1]` was longer than 300 characters. The model had pasted a verbatim
  quote there; the prompt said "taken from a quote you cite", which invites copying. The agent sent the error
  back and the model answered again (26 s). Another call followed, so that answer was rejected
  too (its conditions were pasted quotes again; the exact error was not read), and that call was
  still running when the node's 90 s were over.
- **Fix:** the prompt now asks for one short sentence in the model's own words (at most 200
  characters) and says that a pasted quote is rejected; the schema shows the same rule
  (`Finding.monetization_conditions` items). `NODE_TIMEOUT_S` is 120. One real SoundCloud check
  with the same input after the change took 45 s, with two conditions of 109 and 97 characters and
  no error. That is one run: it shows the repeated answer did not happen then, not that it cannot.
- **Not changed:** a lower reasoning effort of the model, or running the platform checks in
  parallel, would cut the run time further. Neither was tried; the first changes what the model
  concludes and needs the baseline eval, the second changes the cost accounting and the step order
  of the UI.

To find this yourself: filter the trace by `llm` and `tool`, and read the duration and the
reasoning tokens (`output_token_details`) of each call; a call right after a `ToolMessage` that
starts with "Error: Failed to parse structured output" is a rejected answer.

## Limits

- Traces exist only for runs made while tracing was on (live: since it was enabled; local: only
  when switched on); other runs can be inspected only through the state, the report and the log.
- The log has no run id on every line and no central collection; on Railway it is the service log.
- LangSmith shows its own token and cost figures; they can differ from `NodeUsage`, which is what
  the budget uses.
- What a trace contains and how long it is kept: [security.md](security.md).
