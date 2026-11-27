"""POST /runs: guarded by the rate limit and the daily budget; it never starts the graph."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunCreated, RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import create_run, todays_cost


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
        spent = await todays_cost(db)
        if spent >= settings.daily_budget_usd:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Daily budget of ${settings.daily_budget_usd:.2f} reached "
                f"(${spent:.2f} spent today, UTC). Try again tomorrow.",
            )
        run_id = uuid4().hex  # also the LangGraph thread_id
        await create_run(db, run_id, track.model_dump_json())
        return RunCreated(run_id=run_id, status=RunStatus.CREATED)

    return router
