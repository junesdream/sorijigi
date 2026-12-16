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

from music_rights_agent.api import responses
from music_rights_agent.api.audio import create_router as create_audio_router
from music_rights_agent.api.audio_check import create_router as create_audio_check_router
from music_rights_agent.api.audio_info import create_router as create_audio_info_router
from music_rights_agent.api.auth import router as auth_router
from music_rights_agent.api.catalogs import create_router as create_catalogs_router
from music_rights_agent.api.policy_checks import create_router as create_policy_checks_router
from music_rights_agent.api.run_create import create_router
from music_rights_agent.api.runs import router as runs_router
from music_rights_agent.api.security import (
    check_access_config,
    make_api_rate_limit,
    require_access_code,
)
from music_rights_agent.audio.worker import AudioWorker
from music_rights_agent.config import Settings, get_settings
from music_rights_agent.graph.builder import build_graph
from music_rights_agent.schemas.health import Health
from music_rights_agent.storage.audio_jobs import fail_interrupted_jobs, init_audio_jobs_table
from music_rights_agent.storage.catalogs import init_catalogs_table
from music_rights_agent.storage.policy_checks import (
    fail_interrupted_checks,
    init_policy_checks_table,
)
from music_rights_agent.storage.rechecks import init_rechecks_table
from music_rights_agent.storage.runs import init_runs_table
from music_rights_agent.storage.upload_packs import init_upload_packs_table


def create_app(
    settings: Settings | None = None, audio_worker: AudioWorker | None = None
) -> FastAPI:
    """Build the app. Tests pass their own Settings (e.g. a temp data_dir) and, for the audio
    job API, a worker (the default is the local one, made on the first upload)."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Same graph + checkpointer setup as the CLI; opened once, closed on shutdown.
        check_access_config(settings.access_code, settings.auth_disabled)  # fail closed
        async with build_graph(settings.checkpoint_db) as graph:
            app.state.graph = graph
            app.state.db = graph.checkpointer.conn  # shared SQLite connection
            app.state.active_runs = set()  # run ids with an open stream (409 on a second one)
            app.state.audio_active = set()  # run ids whose audio is being analysed
            app.state.audio_tasks = set()  # the background tasks of the audio jobs
            app.state.pack_active = set()  # run ids whose upload pack is being generated
            app.state.policy_check_active = False  # a policy check is running (409 on a second)
            app.state.policy_tasks = set()  # the background tasks of the policy checks
            app.state.policy_review_lock = asyncio.Lock()  # one policy review at a time
            app.state.audio_lock = asyncio.Semaphore(1)  # one audio analysis at a time
            await init_runs_table(app.state.db)
            await init_catalogs_table(app.state.db)
            await init_upload_packs_table(app.state.db)
            await init_policy_checks_table(app.state.db)
            await init_rechecks_table(app.state.db)
            await init_audio_jobs_table(app.state.db)
            await fail_interrupted_jobs(app.state.db)  # a restart killed their tasks and uploads
            await fail_interrupted_checks(app.state.db)  # a restart killed their tasks
            yield
            # end the running checks and audio jobs while the database is open
            tasks = [*app.state.policy_tasks, *app.state.audio_tasks]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="AI Music Rights & Release Compliance Agent", lifespan=lifespan)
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

    # Order matters: the IP limit runs first, so wrong codes count too. /health and /docs stay
    # public. The 429 of the IP limit is documented on every /runs, /catalogs, /policy-checks and
    # /auth route (json_errors: the stream route does not have a JSON response class).
    documented = responses.json_errors(responses.RATE_LIMITED_API)
    guarded = [
        Depends(make_api_rate_limit(limiter, settings.rate_limit_api)),
        Depends(require_access_code),
    ]
    app.include_router(create_router(limiter, settings), dependencies=guarded, responses=documented)
    app.include_router(
        create_audio_router(limiter, settings), dependencies=guarded, responses=documented
    )
    app.include_router(
        create_audio_info_router(limiter, settings), dependencies=guarded, responses=documented
    )
    app.include_router(
        create_audio_check_router(limiter, settings, audio_worker),
        dependencies=guarded, responses=documented,
    )
    app.include_router(runs_router, dependencies=guarded, responses=documented)
    app.include_router(auth_router, dependencies=guarded, responses=documented)
    app.include_router(
        create_catalogs_router(limiter, settings), dependencies=guarded, responses=documented
    )
    app.include_router(
        create_policy_checks_router(limiter, settings), dependencies=guarded, responses=documented
    )

    @app.get("/health")
    def health() -> Health:
        return Health(status="ok", audio_mode=settings.audio_mode)

    return app


app = create_app()
