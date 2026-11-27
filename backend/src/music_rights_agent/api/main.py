"""FastAPI application: create_app() factory and the module-level `app`."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from music_rights_agent.api.audio import create_router as create_audio_router
from music_rights_agent.api.run_create import create_router
from music_rights_agent.api.runs import router as runs_router
from music_rights_agent.api.security import require_access_code, warn_if_open
from music_rights_agent.config import Settings, get_settings
from music_rights_agent.graph.builder import build_graph
from music_rights_agent.schemas.health import Health
from music_rights_agent.storage.runs import init_runs_table


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings (e.g. a temp data_dir)."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Same graph + checkpointer setup as the CLI; opened once, closed on shutdown.
        warn_if_open(settings.access_code)
        async with build_graph(settings.checkpoint_db) as graph:
            app.state.graph = graph
            app.state.db = graph.checkpointer.conn  # shared SQLite connection
            app.state.active_runs = set()  # run ids with an open stream (409 on a second one)
            app.state.audio_active = set()  # run ids whose audio is being analysed
            app.state.audio_lock = asyncio.Semaphore(1)  # one audio analysis at a time
            await init_runs_table(app.state.db)
            yield

    app = FastAPI(title="AI Music Rights & Compliance Agent", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Rate limit per client IP (behind a proxy it needs uvicorn --proxy-headers: security.md).
    limiter = Limiter(key_func=get_remote_address)  # one per app: in-memory counters
    app.state.limiter = limiter
    app.state.settings = settings

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse({"detail": f"Rate limit exceeded: {exc.detail}"}, status_code=429)

    guarded = [Depends(require_access_code)]  # /health and /docs stay public
    app.include_router(create_router(limiter, settings), dependencies=guarded)
    app.include_router(create_audio_router(limiter, settings), dependencies=guarded)
    app.include_router(runs_router, dependencies=guarded)

    @app.get("/health")
    def health() -> Health:
        return Health(status="ok", audio_enabled=settings.audio_enabled)

    return app


app = create_app()
