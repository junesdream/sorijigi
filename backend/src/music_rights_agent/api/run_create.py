"""POST /runs: guarded by the rate limit and the daily budget; it never starts the graph."""

from uuid import uuid4

from fastapi import APIRouter, Request, status
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunCreated, RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import create_run


def create_router(limiter: Limiter, settings: Settings) -> APIRouter:
    """Router with the one route that needs the limiter (its limit comes from the settings)."""
    router = APIRouter(prefix="/runs", tags=["runs"])

    @router.post(
        "",
        status_code=status.HTTP_201_CREATED,
        response_model=RunCreated,
        responses={**responses.UNAUTHORIZED, **responses.UNPROCESSABLE_INPUT,
                   **responses.RATE_LIMITED},
    )
    @limiter.limit(settings.rate_limit_runs)  # needs the `request` argument
    async def post_run(request: Request, track: TrackInput) -> RunCreated:
        db = request.app.state.db
        await ensure_daily_budget(db, settings)
        run_id = uuid4().hex  # also the LangGraph thread_id
        await create_run(db, run_id, track.model_dump_json())
        return RunCreated(run_id=run_id, status=RunStatus.CREATED)

    return router
