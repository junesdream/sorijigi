"""Policy watcher: POST /policy-checks runs a check, GET /policy-checks/latest shows the last one.

A check fetches the live page of every policy snapshot, compares it with the snapshot and lets
the model judge whether a difference matters for AI disclosure or monetization
(policy_watch/runner.py). It only reports: it never changes a snapshot or the index.
The POST runs the whole check before it answers (a few seconds to about a minute).
"""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import ValidationError
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.budget import ensure_daily_budget
from music_rights_agent.config import Settings
from music_rights_agent.policy_watch.fetch import make_client
from music_rights_agent.policy_watch.runner import run_policy_check
from music_rights_agent.schemas.policy_watch import PolicyCheck
from music_rights_agent.storage.policy_checks import (
    latest_policy_check_json,
    save_policy_check,
)


async def _latest(db) -> PolicyCheck | None:
    stored = await latest_policy_check_json(db)
    if stored is None:
        return None
    try:
        return PolicyCheck.model_validate_json(stored)
    except ValidationError:  # written by an older version: ignore it
        return None


def create_router(limiter: Limiter, settings: Settings) -> APIRouter:
    """Router of the policy check routes (the rate limit of the POST comes from the settings)."""
    router = APIRouter(prefix="/policy-checks", tags=["policy checks"])

    @router.post(
        "",
        status_code=status.HTTP_201_CREATED,
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.CONFLICT_POLICY_CHECK,
                   **responses.RATE_LIMITED_POLICY_CHECK},
    )
    @limiter.limit(settings.rate_limit_policy_checks)  # needs the `request` argument
    async def post_policy_check(request: Request) -> PolicyCheck:
        """Check every snapshot against its live page and store the result."""
        state = request.app.state
        if state.policy_check_active:  # claimed before any await, like the other services
            raise HTTPException(status.HTTP_409_CONFLICT, "a policy check is already running")
        state.policy_check_active = True
        try:
            await ensure_daily_budget(state.db, settings)
            previous = await _latest(state.db)
            async with make_client(settings.policy_fetch_timeout_s) as client:
                check = await run_policy_check(settings, client, previous)
            await save_policy_check(
                state.db, check.check_id, check.created_at, check.cost_usd,
                check.model_dump_json(),
            )
            return check
        finally:
            state.policy_check_active = False

    @router.get(
        "/latest",
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.NOT_FOUND_POLICY_CHECK},
    )
    async def get_latest_policy_check(request: Request) -> PolicyCheck:
        """The most recent stored policy check."""
        check = await _latest(request.app.state.db)
        if check is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no policy check has been run yet")
        return check

    return router
