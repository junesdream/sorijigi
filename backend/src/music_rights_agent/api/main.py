"""FastAPI application: create_app() factory and the module-level `app`."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from music_rights_agent.api import responses
from music_rights_agent.api.audio import create_router as create_audio_router
from music_rights_agent.api.audio_check import create_router as create_audio_check_router
from music_rights_agent.api.audio_info import create_router as create_audio_info_router
from music_rights_agent.api.auth import create_router as create_auth_router
from music_rights_agent.api.catalogs import create_router as create_catalogs_router
from music_rights_agent.api.owner import owner_key
from music_rights_agent.api.policy_checks import create_router as create_policy_checks_router
from music_rights_agent.api.run_create import create_router
from music_rights_agent.api.runs import create_router as create_runs_router
from music_rights_agent.api.security import (
    API_LIMIT_SCOPE,
    check_access_config,
    make_ip_limit,
    make_origin_check,
)
from music_rights_agent.audio.worker import AudioWorker
from music_rights_agent.auth.backend import build_auth
from music_rights_agent.auth.manager import PASSWORD_HELPER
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
from music_rights_agent.storage.users import ensure_demo_user, init_users_table


def create_app(
    settings: Settings | None = None, audio_worker: AudioWorker | None = None
) -> FastAPI:
    """Build the app. Tests pass their own Settings (e.g. a temp data_dir) and, for the audio
    job API, a worker (the default is the local one, made on the first upload)."""
    settings = settings or get_settings()
    kit = build_auth(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Same graph + checkpointer setup as the CLI; opened once, closed on shutdown.
        # fail closed
        check_access_config(settings.access_code, settings.auth_disabled, settings.auth_secret)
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
            await init_users_table(app.state.db)
            await ensure_demo_user(app.state.db, PASSWORD_HELPER.hash)
            await init_runs_table(app.state.db)  # after the users: legacy runs go to the demo user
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
        expose_headers=["Retry-After"],  # the page says when to try again (a browser hides it)
    )
    # The limits of the routes are per signed-in user, the client IP is the key before there is
    # one (behind a proxy the IP needs uvicorn --proxy-headers: security.md).
    limiter = Limiter(key_func=owner_key)  # one per app: in-memory counters
    app.state.limiter = limiter
    app.state.settings = settings

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse({"detail": f"Rate limit exceeded: {exc.detail}"}, status_code=429)

    # Order matters: the IP limit runs first, so refused requests count too (wrong passwords and
    # invite codes). /health and /docs stay public, so do the routes that sign in or up. The 429
    # of the IP limit and the 403 of the origin check are documented on every route (json_errors:
    # the stream route does not have a JSON response class).
    documented = responses.json_errors(responses.RATE_LIMITED_API, responses.FORBIDDEN_ORIGIN)
    ip_limit = Depends(make_ip_limit(limiter, settings.rate_limit_api, API_LIMIT_SCOPE))
    origin_check = Depends(make_origin_check(settings.cors_origin_list))
    public = [ip_limit, origin_check]
    guarded = [*public, Depends(kit.current_owner)]  # every route of user data needs a session
    login_limit = Depends(make_ip_limit(limiter, settings.rate_limit_login, "login"))

    app.include_router(create_router(kit, limiter, settings), dependencies=guarded,
                       responses=documented)
    app.include_router(create_audio_router(kit, limiter, settings), dependencies=guarded,
                       responses=documented)
    app.include_router(create_audio_info_router(kit, limiter, settings), dependencies=guarded,
                       responses=documented)
    app.include_router(create_audio_check_router(kit, limiter, settings, audio_worker),
                       dependencies=guarded, responses=documented)
    app.include_router(create_runs_router(kit), dependencies=guarded, responses=documented)
    app.include_router(create_catalogs_router(kit, limiter, settings), dependencies=guarded,
                       responses=documented)
    app.include_router(create_policy_checks_router(kit, limiter, settings), dependencies=guarded,
                       responses=documented)
    app.include_router(create_auth_router(kit, limiter, settings), dependencies=public,
                       responses=documented)
    # POST /auth/login and /auth/logout are fastapi-users' routes.
    app.include_router(
        kit.fastapi_users.get_auth_router(kit.backend), prefix="/auth", tags=["auth"],
        dependencies=[*public, login_limit], responses=documented,
    )

    @app.get("/health")
    def health() -> Health:
        return Health(status="ok", audio_mode=settings.audio_mode)

    return app


app = create_app()
