# 🎛️ SORIJIGI 소리지기

*keeper of sound* · AI Music Rights & Release Compliance Agent

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-package_manager-DE5FE9)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent_harness-1C3C3C)
![LangChain](https://img.shields.io/badge/LangChain-agents_%26_middleware-1C3C3C)
![OpenRouter](https://img.shields.io/badge/OpenRouter-gpt--5--mini-6566F1)
![Chroma](https://img.shields.io/badge/Chroma-vector_DB-FF6446)
![SQLite](https://img.shields.io/badge/SQLite-checkpoints-003B57?logo=sqlite&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![LangSmith](https://img.shields.io/badge/LangSmith-tracing-2F6FEB)
![Railway](https://img.shields.io/badge/Railway-backend-0B0D0E?logo=railway&logoColor=white)
![Vercel](https://img.shields.io/badge/Vercel-frontend-000000?logo=vercel&logoColor=white)

<p align="justify">
Musicians, producers, YouTube creators and labels who release music made with AI tools, on their own or through a label,
often don't know before the upload whether a platform wants an AI label and whether the track may
earn money. That holds for a fully generated song as much as for a track where AI only did the
mastering. The rules differ by platform (YouTube, YouTube Music and Content ID, Spotify, Apple
Music, Deezer, SoundCloud), change often, and come on top of the AI tool's own license (Suno, Udio
and others). SORIJIGI checks one track or a whole album against dated policy snapshots: one
verdict per platform, verbatim quotes as evidence, and a human approves before the report is
final. Run locally, it can also compare the sound of a track with reference songs through audio
embeddings.
</p>

- **Live:** https://sorijigi.vercel.app (sign up with an email and a password)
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

---

## ✨ What it does

| Feature | What it does |
|---|---|
| ✅ Check | One track, one verdict per platform (`allowed`, `allowed_with_conditions`, `not_allowed`, `unclear`) with monetization, to-dos and quotes; approve, override or reject the draft; a report with a summary, charts and one page per check |
| 💿 Album | Shared facts once, one row per track (or a CSV upload); one run per track, one shared budget; approve all clean tracks at once |
| 📦 Upload pack | After approval: a disclosure text and a checklist per platform; the checklist items are copied from the approved report |
| 👀 Policy watcher | Compares the live policy pages with the snapshots (difflib), the model judges which changes matter; marks affected runs for a re-check |
| 🕘 History · ❓ Help | Earlier runs; a help page with FAQ and glossary |
| 🎧 Audio | **Live (light):** an optional WAV, FLAC or MP3 shows length, format and tags and plays in the browser. **Local (full):** similarity search with audio embeddings (below); it needs about 2 GB RAM, more than the free Railway plan, so it is off in the live service |

---

## 🎬 Demo

The audio check is locked on the live site because it needs more memory than the free hosting plan
offers. This short video shows the full flow running locally:

https://github.com/user-attachments/assets/685af705-5fbc-44ee-94b0-68f54139b1ce

---

## 🔎 How it works

- **Policy RAG.** 21 policy snapshots (dated copies of platform and AI tool terms) are split into
  one chunk per section, embedded with `text-embedding-3-small` and stored in ChromaDB. Each check
  is an agent that writes its own search queries, retrieves only the sources of its platform, and
  answers with structured output; code keeps only quotes that appear word for word in the policy.
- **Audio embeddings.** CLAP turns 10-second windows of audio into vectors. An uploaded track is
  compared with openly licensed reference songs in a second Chroma collection, and the most similar
  songs are shown with a score: a style hint, never a verdict
  ([audio_eval.md](docs/evaluation/audio_eval.md)).
- **Harness.** One graph node per check, a checkpoint after every step, limits on calls, time and
  cost, and a human review before the report is final.

---

## 🏗️ Architecture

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

Catalog, Upload pack, Policy watcher and History are API routes around this graph, not part of it;
details in [architecture](docs/design/architecture.md). `backend/` holds the API, the graph, the
RAG code and the checks; `frontend/` is a Next.js app with a typed API client generated from the
OpenAPI schema.

---

## 🧰 Tech stack

| Layer | Tools |
|---|---|
| Agent and API | Python 3.12, FastAPI, LangGraph (graph, checkpoints, interrupt), LangChain (`create_agent`, limit, retry and PII middleware), Pydantic |
| Models | OpenRouter: `openai/gpt-5-mini` (agent), `anthropic/claude-sonnet-5.5` (eval judge), `openai/text-embedding-3-small` (text embeddings); CLAP `laion/clap-htsat-unfused` (audio embeddings, local) |
| Data and storage | ChromaDB (policy chunks, audio references), SQLite (checkpoints and runs) |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui |
| Quality | pytest, Playwright, ruff, GitHub Actions, LangSmith |
| Deployment | Railway (Docker), Vercel |

---

## 🚀 Quick start

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22 and an OpenRouter API key.

```bash
# Backend (http://localhost:8000, Swagger at /docs)
cd backend
uv sync
cp .env.example .env        # set OPENROUTER_API_KEY and AUTH_SECRET (32+ chars); or AUTH_DISABLED=true
uv run python -m music_rights_agent.rag.ingest      # builds the policy index (skips if current)
uv run uvicorn music_rights_agent.api.main:app --reload

# Frontend (http://localhost:3000), in a second terminal from the repo root
cd frontend
npm install
cp .env.example .env.local  # NEXT_PUBLIC_API_URL must point to the backend
npm run dev
```

Checks: `cd backend && uvx ruff check . && uv run pytest`, `cd frontend && npm run lint`, and
`npm run test:e2e` (Playwright with a fake API; it builds and starts the app itself). After a
backend schema change run `npm run gen:api` and commit `lib/api-types.ts`. Without the frontend,
the same flow runs in the terminal: `uv run python -m music_rights_agent.cli evals/cases/ai_persona_multi.json`.
Audio embeddings (local): `uv sync --extra audio` and `AUDIO_MODE=full` in `.env`; see `AGENTS.md`.

---

## 📂 Docs

| File | Content |
|---|---|
| [docs/decisions.md](docs/decisions.md) | The decision log: what, why, alternative and what was learned, one step each |
| [docs/design/architecture.md](docs/design/architecture.md) | Components, graph nodes, state and resume, API endpoints, key design choices |
| [docs/design/security.md](docs/design/security.md) | PII masking, login, open sign-up, rate limit, budget, audio upload, prompt injection |
| [docs/design/deployment.md](docs/design/deployment.md) | Railway and Vercel setup, CORS, release, rollback, failure cases |
| [docs/design/catalog.md](docs/design/catalog.md), [upload_pack.md](docs/design/upload_pack.md), [policy_watch.md](docs/design/policy_watch.md) | Catalog mode, upload pack, policy watcher |
| [docs/design/observability.md](docs/design/observability.md) | What is recorded where (LangSmith, usage, logs), debugging a run |
| [docs/design/agentic_coding.md](docs/design/agentic_coding.md) | How the project was built with Claude Code |
| [docs/evaluation/iterations.md](docs/evaluation/iterations.md) | Prompt iterations and an overview of all evals: [retrieval](docs/evaluation/retrieval_eval.md), [models](docs/evaluation/model_ablation.md), [tool](docs/evaluation/tool_ablation.md), [judge](docs/evaluation/judge_eval.md), [injection](docs/evaluation/injection_eval.md), [baseline](docs/evaluation/baseline_eval.md), [resume](docs/evaluation/resume.md), [audio](docs/evaluation/audio_eval.md), [user test](docs/evaluation/user_test.md) |
| [docs/reviews/](docs/reviews/2026-12-01-core-review.md), [docs/limitations.md](docs/limitations.md) | Code reviews, known limits and candidate next steps |
| [AGENTS.md](AGENTS.md) | Folder map, rules and commands for contributors and coding agents |

---

**RainbowDev** ([@junesdream](https://github.com/junesdream)) – AI Engineering • Software & Full-Stack Development • Electronic Music