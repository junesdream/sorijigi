# AGENTS.md

## Project goal

AI Music Rights & Release Compliance Agent: an agent that checks a track or an album made with AI
tools against platform policies (AI disclosure, monetization, Content ID) and the AI tool's
license. A LangGraph workflow runs one check per selected platform; each check retrieves dated
policy snapshots (RAG over ChromaDB), the LLM assesses the case via structured output with
verbatim quotes, and a human reviews the draft. FastAPI backend, Next.js frontend. The output is
informational only and **not legal advice**.

## Folder map

```
backend/
  src/music_rights_agent/
    config.py     # settings (pydantic-settings, .env)
    llm.py        # the only place that talks to an LLM
    schemas/      # Pydantic input/output models
    rag/          # document loading, chunking, ChromaDB retrieval
    graph/        # LangGraph nodes, state, workflow
    api/          # FastAPI app and routes
    auth/         # users, login (fastapi-users), operator CLI (claim-demo, set-password)
    storage/      # persistence (checkpoints, SQLite)
  evals/          # evaluation datasets and scripts
  tests/          # pytest tests
  data/           # policies and local data (chroma/ is git-ignored)
frontend/         # Next.js app (TypeScript, Tailwind)
docs/             # design, evaluation, images
```

## Rules

- All LLM calls go through `llm.py` only.
- Use Pydantic schemas for every input and output.
- The LLM decides via structured output. Code checks it and may only downgrade a result
  (for example to `unclear`); it never invents a verdict.
- No growing keyword lists or hard-coded decision rules.
- Check existing libraries (LangGraph, LangChain middleware) before writing custom logic.
- One responsibility per module. Warn if a file exceeds ~300 lines.
- Code, UI and docs are in English.
- README stays short; details go to `docs/`.
- Max line length 100 (ruff E501), including docstrings, comments and test names; check this
  before handing over.

## Frontend

- Next.js (App Router, TypeScript, Tailwind, shadcn/ui) in `frontend/`; no `src/` dir. Folders:
  `app/` routes, `components/` (`ui/` = shadcn), `lib/` (API client, session, utils).
- The Next.js version has breaking changes: read `frontend/node_modules/next/dist/docs/` first.
- Three languages (en default, de, ko) with next-intl: routes are under `app/[locale]/`, every
  text is in `messages/<locale>/<namespace>.json` (no English in JSX, `aria-label`, `title`,
  `document.title`), internal links and routers come from `@/i18n/navigation`, enum labels from
  `useLabels()`, API failures are data (`ApiProblem`, `useProblemText()`). A text added to
  English needs de and ko with the same `{placeholders}` (`e2e/i18n-messages.spec.ts`). The
  backend takes `language` in the run request; policy quotes stay in the original and evals stay
  English. Details and glossary: `docs/design/i18n.md`.
- API types are generated, never hand-written: with the backend running, `npm run gen:api`
  rewrites `lib/api-types.ts` from `http://localhost:8000/openapi.json`. Commit the result (the
  Vercel build must not need the backend). Re-run it whenever the backend schema changes.
- Calls to the API go through the typed client in `lib/api.ts` (it sends the session cookie,
  `credentials: "include"`; a 401 ends the session in the page and the gate sends to the login).
  Streaming uses `@microsoft/fetch-event-source`, not `EventSource` (it cannot send
  `credentials: "include"` and headers the same way). Login and sign-up are email + password (the
  sign-up is open: the per-IP sign-up limit and the daily budgets hold the cost); every route of
  user data is owner-scoped (`docs/design/security.md`). Pages of user data sit inside
  `AuthGate` (signed out: redirect to `/login?next=`); `login` and `signup` pages and `help` do
  not. Language menu and account menu are in the header's top bar (`components/header/`).
- Keep files under ~300 lines (generated `lib/api-types.ts` and `components/ui/` excepted).
- What the person typed survives leaving a page: forms keep a draft in sessionStorage
  (`lib/session-draft.ts`) until they are sent. Files cannot be kept: say so and ask again.
- Internal links are Next `Link`s in the same tab (the form drafts live in sessionStorage, which
  a new tab does not share); only external links use `target="_blank"`.
- Browser behaviour is tested in `frontend/e2e/` (Playwright, `e2e/fake-api.ts` stands in for the
  backend: no LLM, no cost).

## Audio references (optional)

- `AUDIO_MODE=off|light|full`, off by default. `light` (optional upload, duration/format/tags via
  mutagen, core install, `audio/metadata.py`) needs no extra. `full` (CLAP similarity) needs the
  `audio` extra: `cd backend && uv sync --extra audio` (CI and the core install do not use it).
  Package: `src/music_rights_agent/audio/`. Design and numbers: `docs/evaluation/audio_spike.md`.
- The pinned model revision lives in `audio/constants.py`; never load the CLAP weights (pickle)
  from anywhere else.
- Rebuild the references (30 references + held-out tracks, committed in `backend/data/audio_refs/`):
  `uv sync --extra audio --extra audio-build && uv run python scripts/build_audio_refs.py`, then load
  them into Chroma: `uv run python -m music_rights_agent.audio.refs`. The dataset shard goes to the
  git-ignored `data/audio_refs/_cache`; do not commit audio. Re-run it when the model revision changes.
- The landmark index (stage B) is the whole audited FMA pack, 5,825 tracks, `hashbits` 21:
  `scripts/pack_collection.py`, `scripts/landmark_index.py build --collection
  data/audio_pack/collection.json --hashbits 21`, `scripts/pack_dedupe.py` against that build, then
  `pack_collection.py` and the build again (twins of eval tracks out); details and limits in
  `docs/evaluation/audio_landmark_index.md` section 6. Stage G searches the same tracks in
  `data/audio_style` (committed; `scripts/style_refs.py build --reuse data/audio_style`, then
  `python -m music_rights_agent.audio.refs --style`) and has no bands (`audio_style.md`).
- Stage A2 (a paid recognition service, AudD; off: `AUDIO_RECOGNITION=audd` plus
  `AUDD_API_TOKEN`) is the only stage that sends audio (three 12 s excerpts) to another service;
  `GET /health` says so to the form. Tests use a fake transport: never make a real request from a
  test. Vendors, prices and terms: `docs/evaluation/audio_recognition_apis.md`.
- Score bands are measured, not guessed: `cd backend && uv run --extra audio --extra audio-build
  --extra audio-eval python evals/audio_eval.py` (needs the cached shard; CPU only, no LLM).
  Results: `docs/evaluation/audio_eval.md`. Re-run it after changing the model or the references.

- Audio check (step 5, local): `AUDIO_MODE=check` runs a job (`POST /runs/{id}/audio-jobs`, poll
  `GET .../{job_id}`; owner-scoped like the run: somebody else's run answers 404; the card's texts
  are in `messages/<locale>/audio.json` under `check`) with stages A (AcoustID), B (landmark) and G (CLAP) in a local worker
  behind the `AudioWorker` Protocol (`audio/worker.py`). One command installs everything:
  `cd backend && scripts/setup_audio.sh` (`--check` only verifies; it also installs basic-pitch,
  which `uv sync` removes). Bands are computed by the backend on read (`audio/check_bands.py`).
  Contract and limits: `docs/design/audio_job_api.md`. Stage F (SONICS detector, owner-only,
  off by default: `AUDIO_DETECTOR=true` plus `AUDIO_NONCOMMERCIAL`, and `--extra audio-detector`) loads its pickled weights only from the
  pinned revisions in `audio/constants.py` (hash-checked, `weights_only=True`); its measured
  error rates are in `docs/evaluation/audio_detector.md`. Stage C (Demucs stems, `noncommercial`,
  `audio/stems.py`; offered by default only where the split runs on a GPU: `AUDIO_STEMS=auto|on|off`): `demucs` 4.1.0 is installed by `setup_audio.sh` outside the lock (extra
  `audio-stems` holds the rest); its weights (safetensors) load only from the pinned revision in
  `audio/constants.py`, hash-checked. What it gained: `docs/evaluation/audio_stems.md`. Stages C and F
  run on `AUDIO_DEVICE` (`auto`: CUDA, else Apple MPS if the child-process probe passes, else CPU;
  a failure on the device falls back to the CPU). Timings and the CPU/MPS comparison:
  `docs/evaluation/audio_device.md` (`cd backend && uv run --no-sync python
  evals/audio_device_bench.py --device cpu|mps`, then `--report`).
  Stage D (cover and harmony: Essentia chroma alignment against the pooled chroma of every
  reference, `audio/cover.py`; `noncommercial`, AGPL, off by default: `AUDIO_COVER=true` plus
  `AUDIO_NONCOMMERCIAL`, extra `audio-cover`, index from `cd backend && uv run --no-sync python
  scripts/cover_index.py build` into `data/audio_cover/`). Stage E (the melody line from Basic
  Pitch, compared as intervals, `audio/melody.py`) only adds to D's scores with
  `AUDIO_COVER_MELODY=true`. What they found on the synthetic covers: `docs/evaluation/audio_cover.md`
  (`cd backend && uv run --no-sync python evals/audio_cover_eval.py`; the held-out run is once).

## Retrieval experiment (optional)

- `RERANK=off|cross`, `REWRITE=off|llm`, `CHUNKING=section|overlap|heading|semantic`; the
  defaults are the live behaviour. Another chunking has its own Chroma collection
  (`policies__<name>`), the live `policies` is never touched. Extras: `rerank`, `chunk-semantic`,
  `ragas` (not in CI). Plan: `docs/evaluation/retrieval_experiment_plan.md`; harness, commands
  and differences from the plan: `docs/evaluation/retrieval_harness.md`.
- Held-out sets run only after `evals/freeze.py write`; a run writes a manifest. Result of the
  full retrieval stage: `docs/evaluation/retrieval_experiment_results.md` (no variant passed).
- `RERANK_MODEL` picks one of two pinned rerankers (the default is bge; Jina is non-commercial and
  runs its own code). Ambiguous held-out labels are skipped with `--exclusions <label sidecar>`.

## Commands

```bash
# Backend
cd backend && uv run pytest
cd backend && uvx ruff check .
cd backend && uv run uvicorn music_rights_agent.api.main:app --reload

# Frontend
cd frontend && npm run dev
cd frontend && npm run lint
cd frontend && npm run build
cd frontend && npm run test:e2e   # Playwright, fake API: builds and starts the app itself (port 3000 must be free)
```
