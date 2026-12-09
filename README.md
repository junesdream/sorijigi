# SORIJIGI 소리지기

*keeper of sound* · AI Music Rights & Release Compliance Agent

Creators and small labels who release music made with AI tools face rules that differ by
platform and change often: whether AI content must be labelled, whether a track may earn money,
and how Content ID treats it (YouTube, YouTube Music, Spotify, Apple Music, Deezer, SoundCloud).
On top of that comes the license of the AI tool itself, such as Suno or Udio. SORIJIGI takes a
description of one track and checks each selected platform and the tool's license against dated
policy snapshots. Every answer comes with verbatim quotes from the policy, and a human reviews
the draft before the report is final.

- **Live:** https://music-rights-agent.vercel.app (the access code is available on request)
- **Showcase:** https://showcase.turingcollege.com/project/0e4c2b21-e9cf-4ba7-ace0-ba0cd50a6358
- **Case 5 – agent harness:** the check graph is a harness around the model: checkpoints and
  resume, execution limits, human approval, traces; measured against a simple loop.
  - Resume: 7 of 7 interrupted runs resumed, only the interrupted node ran twice
    ([resume.md](docs/evaluation/resume.md)).
  - Under a crash the harness cost 37 % less than a simple loop
    ([baseline_eval.md](docs/evaluation/baseline_eval.md)).
  - Regression run R2 on the 15 core cases: verdict 93 %, monetization 91 %
    ([iterations.md](docs/evaluation/iterations.md#regression-check-with-edge-cases-and-abstention-r2)).

> **Not legal advice.** The output is informational only and based on policy snapshots with a date.

<p>
  <img src="docs/images/form.png" alt="The home page with the track form" width="57%">
  <img src="docs/images/report.png" alt="The report: result at a glance and charts" width="38%">
</p>

_Screenshots use example data from a fake API, not real model output._

## What it does

- **Check:** one track, one verdict per platform (`allowed`, `allowed_with_conditions`,
  `not_allowed`, `unclear`) with monetization, to-dos and sources; approve, override or reject
  the draft; a report with a summary, charts and one page per check.
- **Catalog:** upload a CSV and check a whole release, one run per track, one shared budget.
- **Upload pack:** after approval, a disclosure text and a checklist per platform.
- **Policy watcher:** compares the live policy pages with the snapshots and flags changes that
  matter; it only reports and marks affected runs for a re-check.
- **History:** the list of earlier runs.
- **Audio (light):** an optional WAV, FLAC or MP3 shows length, format and tags and plays in the
  browser (`AUDIO_MODE=light`; the file is not stored).

## Architecture

```mermaid
flowchart LR
    U[Browser] --> V[Next.js on Vercel]
    V -->|"HTTPS, SSE, X-Access-Code"| A[FastAPI on Railway]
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

Catalog, Upload pack, Policy watcher and History are API routes around this graph, not part of it;
details in [architecture](docs/design/architecture.md).

`backend/` holds the API, the graph, the RAG code and the checks; `frontend/` is a Next.js app
with a typed API client generated from the OpenAPI schema.

## Quick start

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22 and an OpenRouter API key.

```bash
# Backend (http://localhost:8000, Swagger at /docs)
cd backend
uv sync
cp .env.example .env        # set OPENROUTER_API_KEY and ACCESS_CODE (12+ chars; or AUTH_DISABLED=true)
uv run python -m music_rights_agent.rag.ingest      # builds the policy index (skips if current)
uv run uvicorn music_rights_agent.api.main:app --reload

# Frontend (http://localhost:3000)
cd frontend
npm install
cp .env.example .env.local  # NEXT_PUBLIC_API_URL must point to the backend
npm run dev
```

Checks: `cd backend && uvx ruff check . && uv run pytest`, `cd frontend && npm run lint`, and
`npm run test:e2e` (Playwright with a fake API; it builds and starts the app itself). After a backend schema
change run `npm run gen:api` and commit `lib/api-types.ts`. Without the frontend, the same flow
runs in the terminal: `uv run python -m music_rights_agent.cli evals/cases/ai_persona_multi.json`.

## Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | The decision log: what, why, alternative and what was learned, one step each |
| [docs/design/architecture.md](docs/design/architecture.md) | Components, graph nodes, state and resume, API endpoints, key design choices |
| [docs/design/security.md](docs/design/security.md) | PII masking, access code, rate limit, budget, audio upload, prompt injection |
| [docs/design/deployment.md](docs/design/deployment.md) | Railway and Vercel setup, CORS, release, rollback, failure cases |
| [docs/design/catalog.md](docs/design/catalog.md), [upload_pack.md](docs/design/upload_pack.md), [policy_watch.md](docs/design/policy_watch.md) | Catalog mode, upload pack, policy watcher |
| [docs/design/observability.md](docs/design/observability.md) | What is recorded where (LangSmith, usage, logs), debugging a run |
| [docs/design/agentic_coding.md](docs/design/agentic_coding.md) | How the project was built with Claude Code |
| [docs/evaluation/iterations.md](docs/evaluation/iterations.md) | Prompt iterations and an overview of all evals: [retrieval](docs/evaluation/retrieval_eval.md), [models](docs/evaluation/model_ablation.md), [tool](docs/evaluation/tool_ablation.md), [judge](docs/evaluation/judge_eval.md), [injection](docs/evaluation/injection_eval.md), [baseline](docs/evaluation/baseline_eval.md), [resume](docs/evaluation/resume.md), [audio](docs/evaluation/audio_eval.md), [user test](docs/evaluation/user_test.md) |
| [docs/reviews/](docs/reviews/2026-12-01-core-review.md), [docs/limitations.md](docs/limitations.md) | Code reviews, known limits and candidate next steps |
| [AGENTS.md](AGENTS.md) | Folder map, rules and commands for contributors and coding agents |
