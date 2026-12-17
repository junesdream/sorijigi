"""POST /runs: guarded by the login, the rate limit and the budgets; it never starts the graph."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, status
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunCreated, RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import create_run


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """Router with the one route that needs the limiter (its limit comes from the settings)."""
    router = APIRouter(prefix="/runs", tags=["runs"])

    @router.post(
        "",
        status_code=status.HTTP_201_CREATED,
        response_model=RunCreated,
        responses={**responses.UNAUTHORIZED, **responses.UNPROCESSABLE_INPUT,
                   **responses.RATE_LIMITED},
    )
    @limiter.limit(settings.rate_limit_runs)  # per user; needs the `request` argument
    async def post_run(
        request: Request, track: TrackInput, user: Annotated[User, Depends(kit.current_owner)]
    ) -> RunCreated:
        db = request.app.state.db
        await ensure_daily_budget(db, settings, str(user.id))
        run_id = uuid4().hex  # also the LangGraph thread_id
        await create_run(db, run_id, track.model_dump_json(), owner_id=str(user.id))
        return RunCreated(run_id=run_id, status=RunStatus.CREATED)

    return router
