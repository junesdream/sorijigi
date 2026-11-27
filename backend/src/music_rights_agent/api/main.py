"""FastAPI application: create_app() factory and the module-level `app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from music_rights_agent.api.runs import router as runs_router
from music_rights_agent.config import Settings, get_settings
from music_rights_agent.graph.builder import build_graph
from music_rights_agent.storage.runs import init_runs_table


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings (e.g. a temp data_dir)."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Same graph + checkpointer setup as the CLI; opened once, closed on shutdown.
        async with build_graph(settings.checkpoint_db) as graph:
            app.state.graph = graph
            app.state.db = graph.checkpointer.conn  # shared SQLite connection
            app.state.active_runs = set()  # run ids with an open stream (409 on a second one)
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
    app.include_router(runs_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
