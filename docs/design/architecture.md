# Architecture

One page: the parts, the graph, how a run is stored and resumed, the API, and where the key
choices are explained (numbers refer to the steps in [../decisions.md](../decisions.md)).

```mermaid
flowchart LR
    U[Browser] --> V[Next.js on Vercel]
    V -->|"HTTPS, SSE, session cookie"| A[FastAPI on Railway]
    A --> G

    subgraph G[LangGraph workflow]
        direction TB
        L[license_check] --> P["platform checks, one node each"]
        P --> R[build_report]
        R --> H["human_review: approve, edit or reject"]
        H --> F[finalize]
    end

    G -. search policies .-> C[("ChromaDB: policy chunks")]
    G -. model calls .-> O[OpenRouter]
    G -. checkpoints .-> S[("SQLite: checkpoints and runs")]
    G -. traces, if on .-> T[LangSmith]
    A -. optional, off by default .-> AU["Audio: light (mutagen) or full (CLAP and reference songs)"]
```

## Components

| Component | Role | Detail |
|---|---|---|
| Next.js (Vercel) | Form, live run page, review, report | Calls the API directly; `NEXT_PUBLIC_API_URL` is set at build time |
| FastAPI (Railway) | Routes, login, per-user rate limit and daily budget, SSE | `api/`; one app, one process, one volume |
| LangGraph | The workflow: one node per check, a review interrupt | `graph/`; state in `graph/state.py` |
| ChromaDB | Policy chunks (cosine, metadata `source`), `data/chroma/` | `rag/`; top 4 per source (2 per source if a node has several) |
| SQLite `data/app.db` | LangGraph checkpoints and the `runs` table (status, input, cost) | `storage/`; same file, same connection |
| OpenRouter | The only model provider: agent model, embeddings | `llm.py` is the only code that creates clients |
| LangSmith | Optional traces of nodes, model and tool calls | On live, off locally by default: [observability.md](observability.md) |

## Graph nodes, in order

| # | Node | What it does | LLM |
|---|---|---|---|
| 1 | `license_check` | Judges the track against the AI tool's terms (Suno, Udio). No AI tool: no finding; a tool without terms in the index: an `unclear` finding | yes |
| 2 | `youtube_channel`, `youtube_music_cid`, `spotify`, `apple_music`, `deezer`, `soundcloud` | Only the selected platforms, in this order (`graph/routing.py`), each limited to its own sources. Stops early once `MAX_COST_USD` is reached | yes |
| 3 | `build_report` | Aggregates the findings into a draft `Report`: evidence from index metadata, totals, `error` per failed or budget-skipped check | no |
| 4 | `human_review` | `interrupt()` with the draft; validates the reviewer's `ReviewDecision` (a missing reason pauses again) | no |
| 5 | `finalize` | Applies the decision: status, overrides (the model verdict stays visible), comment, time | no |

Each check (`graph/agent.py: run_check`) is a LangChain agent: it searches with `search_policy`,
answers with a structured `Finding`, and the code then drops quotes that are not verbatim in the
chunk and makes verdict and monetization consistent with the listed conditions. Limits (model and
tool calls, 120 s), PII masking of the model input and retries are middleware; a check that is
stopped or fails becomes an `unclear` finding with an error, never a crash.

## State, checkpoint and resume

| Item | How |
|---|---|
| State | `GraphState`: `track`, `findings`, `errors`, `usage` (lists that add up), `total_cost_usd`, `report`, `review` |
| Thread | `run_id` (uuid) is the LangGraph `thread_id`; a row in `runs` holds the input, status and cost |
| Checkpoint | After every step, `durability="sync"`: only the node that was running is repeated on resume |
| Pause | `human_review` interrupts; status `review_required`; the draft is in the checkpoint |
| Resume | `GET /runs/{id}/stream` again (or CLI `--resume <thread_id>`): it reads the checkpoint and continues, re-sends the review request, or sends `done`. A stream that breaks (connection reset, server reload, a proxy cut) stops the running node; the run page then reconnects by itself once the server has released the run (about 30 s at most, `lib/use-run.ts`) |
| Interruption | A client disconnect cancels the running node, marks the run `interrupted`; finished nodes stay |
| Statuses | `created`, `running`, `review_required`, `done`, `error`, `interrupted` |

## API

All `/runs`, `/catalogs` and `/policy-checks` routes need a signed-in user (session cookie from `POST /auth/login`; sign-up is open: email and password) and only show the user's own runs and catalogs; `/health`, `/docs` and the `/auth` routes are public ([security.md](security.md)).

| Endpoint | Purpose |
|---|---|
| `POST /runs` | Validate a `TrackInput`, create a run (201, `run_id`); per-IP rate limit and daily budget (429) |
| `GET /runs/{id}/stream` | SSE: `node_started`, `node_finished` (verdict, tokens, cost, time), `review_required`, `done`, `error`; starts or resumes; 409 if already streaming |
| `GET /runs/{id}` | `RunView`: status, input, draft or final report, next nodes, findings, usage, cost, `needs_recheck` |
| `POST /runs/{id}/review` | Resume with a `ReviewDecision`; the final report, 409 if not waiting, 422 if invalid |
| `POST /runs/{id}/upload-pack` | After approval: AI-disclosure text and upload checklist per chosen platform, every item tied to a finding; cached ([upload_pack.md](upload_pack.md)) |
| `POST /runs/{id}/audio` | Optional style hint from an upload; 404 unless `AUDIO_MODE=full` |
| `POST /runs/{id}/audio-info` | Optional upload, light mode: duration, format and tags read with mutagen, no similarity; 404 unless `AUDIO_MODE=light` |
| `POST /catalogs` | CSV upload (max 20 rows): one run per track, shared `catalog_id` and budget; 422 lists every bad row ([catalog.md](catalog.md)) |
| `GET /catalogs/{id}` | The catalog's tracks with status, verdicts and cost |
| `POST /policy-checks` | Start a check in the background (202, `check_id`): fetch the live page of every policy snapshot, diff it and let the model judge whether a change matters for AI disclosure or monetization; never edits a snapshot or re-ingests ([policy_watch.md](policy_watch.md)) |
| `GET /policy-checks/{id}` | The check with its `status` (`running`, `done`, `error`); poll it. `GET /policy-checks/latest` is the newest one, 404 if none |
| `POST /policy-checks/{id}/review` | A person accepts or dismisses relevant changes; accepting marks the runs whose approved report cites that snapshot `needs_recheck` (shown in `GET /runs/{id}`) |
| `GET /health` | Status and `audio_mode` |

## Key design choices

| Choice | Why in one line | Step |
|---|---|---|
| One check per node, routing by selected platform | A platform that is not selected never runs and leaves no checkpoint | [4](../decisions.md), [12](../decisions.md) |
| The LLM judges with structured output; code checks and may only downgrade (e.g. to `unclear`), never invents a verdict | No keyword lists or decision rules; quotes are verified verbatim; the downgrades are the consistency rules of `graph/checks.py` | [10](../decisions.md), [11](../decisions.md), [14](../decisions.md) |
| The agent searches the policies itself | A fixed search was measured and did not win | [40](../decisions.md) |
| Human review before a report is final | The output is informational; a person decides | [13](../decisions.md), [28](../decisions.md), [44](../decisions.md) |
| Limits, cost tracking, retries, PII masking | A check stops cleanly; the cost is OpenRouter's, never estimated | [16](../decisions.md), [17](../decisions.md) |
| Sync checkpoints and resume | No finished node is lost or paid twice | [18](../decisions.md), [21](../decisions.md) |
| SSE for live progress | A run takes minutes; the browser needs steps, not a spinner | [20](../decisions.md), [26](../decisions.md) |
| Access code, rate limit, daily budget | A public demo with a paid model | [23](../decisions.md) |
| Deployed as two services, traces on live | Vercel for the UI, Railway with a volume for the API | [46](../decisions.md), [48](../decisions.md) |

More: [security.md](security.md), [deployment.md](deployment.md),
[observability.md](observability.md).
