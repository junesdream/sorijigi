# AI Music Rights & Compliance Agent

Creators and small labels who make music with AI tools such as Suno or Udio have to read the
terms of the tool and of every platform to know whether a track may be released and monetized,
and those terms change. This agent takes a description of one track and checks the license of the
AI tool and each selected platform (YouTube, YouTube Music/Content ID, Spotify, Apple Music,
Deezer, SoundCloud) against curated policy snapshots. A LangGraph workflow runs one check per
node: a tool-calling agent searches the policies (RAG over ChromaDB) and the LLM answers with a
structured finding (verdict, monetization, conditions) and verbatim quotes, which the code
verifies against the policy text. A human reviews the draft report before it is final, and every
step is checkpointed in SQLite.

- **Live:** https://music-rights-agent.vercel.app (the access code is available on request)
- **Showcase:** TODO

> **Not legal advice.** The output is informational only and based on policy snapshots with a date.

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
    A -. optional, off by default .-> AU["Audio similarity: CLAP and reference songs"]
```

The backend (`backend/`) holds the API, the graph, the RAG code and the checks. The frontend
(`frontend/`) is a Next.js app with a typed API client generated from the OpenAPI schema.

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

Checks: `cd backend && uvx ruff check . && uv run pytest`, `cd frontend && npm run lint`. After a
backend schema change, run `npm run gen:api` (backend running) and commit `lib/api-types.ts`.
The Docker image for Railway is `backend/Dockerfile`; the optional audio extra is described in
`AGENTS.md`.

## Usage

1. Open the app and enter the access code.
2. Describe the track: AI tool and plan, which parts are AI-made, distributor, target platforms,
   whether you want to monetize, and free-text notes (treated as data, never as instructions).
3. Watch the checks run step by step. Each platform check ends with a verdict (`allowed`,
   `allowed_with_conditions`, `not_allowed` or `unclear`), the monetization status and quotes
   from the policy, with the link and date of the snapshot.
4. Review the draft: approve it, override a verdict with a reason, or reject it. A check that
   stopped or failed is marked, and approving then needs a comment.
5. Read or print the final report. With `AUDIO_MODE=light` an optional audio file shows its
   length, format and tags (and plays in the browser); with `AUDIO_MODE=full` (local only) it also
   gets a hint of how similar it sounds to licensed reference songs.

![Report](docs/images/report.png)

Without the frontend, the same flow runs in the terminal with a case file and the review prompt:

```bash
cd backend
uv run python -m music_rights_agent.cli evals/cases/ai_persona_multi.json
uv run python -m music_rights_agent.cli --resume <thread_id>   # continue an interrupted run
```

API: `POST /runs` creates a run, `GET /runs/{id}/stream` streams the steps (SSE),
`POST /runs/{id}/review` submits the decision, `GET /runs/{id}` returns the current state,
`POST /runs/{id}/audio-info` (light) or `POST /runs/{id}/audio` (full) takes the optional audio, `GET /health` is public. All `/runs`
endpoints need the header `X-Access-Code`.

## Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | The decision log: what, why, alternative and what was learned, one step each |
| [docs/design/security.md](docs/design/security.md) | PII masking, access code, rate limit, budget, audio upload, prompt injection, review of failed checks |
| [docs/design/deployment.md](docs/design/deployment.md) | Railway and Vercel setup, CORS, release, rollback, failure cases |
| [docs/design/architecture.md](docs/design/architecture.md) | Components, graph nodes, state and resume, API endpoints, key design choices |
| [docs/design/catalog.md](docs/design/catalog.md) | Catalog mode: CSV upload, one run per track, shared budget |
| [docs/design/upload_pack.md](docs/design/upload_pack.md) | Upload pack: disclosure text and checklist per platform after approval |
| [docs/design/policy_watch.md](docs/design/policy_watch.md) | Policy watcher: live pages vs the snapshots, changes relevant to AI disclosure and monetization |
| [docs/design/observability.md](docs/design/observability.md) | What is recorded where (LangSmith, usage, logs), enabling tracing, debugging a run |
| [docs/design/agentic_coding.md](docs/design/agentic_coding.md) | How the project was built with Claude Code: instructions, planning, skills, review, verification |
| [docs/reviews/](docs/reviews/2026-12-01-core-review.md) | Code reviews with a disposition per finding |
| [docs/limitations.md](docs/limitations.md) | Known limits and candidate next steps |
| [docs/evaluation/iterations.md](docs/evaluation/iterations.md) | Prompt iterations, overview of all iterations and of the P8 evals |
| [docs/evaluation/retrieval_eval.md](docs/evaluation/retrieval_eval.md) | Retrieval on an easy and a hard question set, hybrid search |
| [docs/evaluation/model_ablation.md](docs/evaluation/model_ablation.md) | The agent with other models |
| [docs/evaluation/tool_ablation.md](docs/evaluation/tool_ablation.md) | Search tool against fixed search |
| [docs/evaluation/judge_eval.md](docs/evaluation/judge_eval.md) | LLM judge for grounded findings, checked by hand |
| [docs/evaluation/injection_eval.md](docs/evaluation/injection_eval.md) | Prompt-injection attacks on track fields and policy text |
| [docs/evaluation/baseline_eval.md](docs/evaluation/baseline_eval.md) | The graph against a simple loop under simulated faults |
| [docs/evaluation/resume.md](docs/evaluation/resume.md) | Resume after a simulated crash |
| [docs/evaluation/audio_spike.md](docs/evaluation/audio_spike.md), [audio_eval.md](docs/evaluation/audio_eval.md), [audio_smoke.md](docs/evaluation/audio_smoke.md) | Audio similarity: spike, score bands, end-to-end check |
| [AGENTS.md](AGENTS.md) | Folder map, rules and commands for contributors and coding agents |
