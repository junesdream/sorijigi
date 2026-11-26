# AGENTS.md

## Project goal

AI Music Rights & Compliance Agent: an agent that helps creators and small labels check music
usage scenarios (licensing, sampling, sync, distribution) against curated policy documents. A
LangGraph workflow retrieves relevant policies (RAG over ChromaDB), lets the LLM assess the case
via structured output, and returns a transparent, sourced answer through a FastAPI backend and a
Next.js frontend. The output is informational only and **not legal advice**.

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
- The LLM decides via structured output; code only validates.
- No growing keyword lists or hard-coded decision rules.
- Check existing libraries (LangGraph, LangChain middleware) before writing custom logic.
- One responsibility per module. Warn if a file exceeds ~300 lines.
- Code, UI and docs are in English.
- README stays short; details go to `docs/`.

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
```
