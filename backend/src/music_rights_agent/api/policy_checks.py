"""Policy watcher routes: start a check (background), poll it, review its relevant changes.

A check fetches the live page of every policy snapshot, compares it with the snapshot and lets
the model judge whether a difference matters for AI disclosure or monetization
(policy_watch/runner.py). A person then accepts or dismisses each relevant change; accepting
marks the runs whose approved report cites that snapshot as `needs_recheck`. Nothing here
changes a snapshot or the index. Thin routes: the logic is in policy_check_run.py (start) and
policy_review.py (review).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.policy_check_run import start_policy_check
from music_rights_agent.api.policy_review import review_policy_check
from music_rights_agent.api.policy_view import check_for_user
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.policy_watch import PolicyCheck, PolicyReview
from music_rights_agent.storage.policy_checks import get_policy_check, latest_policy_check


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """Router of the policy check routes (the rate limit of the POST comes from the settings)."""
    router = APIRouter(prefix="/policy-checks", tags=["policy checks"])

    @router.post(
        "",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.CONFLICT_POLICY_CHECK,
                   **responses.RATE_LIMITED_POLICY_CHECK},
    )
    @limiter.limit(settings.rate_limit_policy_checks)  # per user; needs the `request` argument
    async def post_policy_check(request: Request) -> PolicyCheck:
        """Start a check in the background. The answer has the `check_id` and status `running`;
        poll `GET /policy-checks/{check_id}` until the status is `done` or `error`."""
        return await start_policy_check(request.app.state, settings)

    # "/latest" must be declared before "/{check_id}", or "latest" would be taken as an id.
    @router.get(
        "/latest",
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.NOT_FOUND_POLICY_CHECK},
    )
    async def get_latest_policy_check(
        request: Request, user: Annotated[User, Depends(kit.current_owner)]
    ) -> PolicyCheck:
        """The most recent check, running or finished (see its `status`)."""
        db = request.app.state.db
        check = await latest_policy_check(db)
        if check is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no policy check has been run yet")
        return await check_for_user(db, check, str(user.id))

    @router.get(
        "/{check_id}",
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.UNKNOWN_POLICY_CHECK},
    )
    async def get_policy_check_by_id(
        check_id: str, request: Request, user: Annotated[User, Depends(kit.current_owner)]
    ) -> PolicyCheck:
        """One check; poll it while its status is `running`."""
        db = request.app.state.db
        check = await get_policy_check(db, check_id)
        if check is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown policy check")
        return await check_for_user(db, check, str(user.id))

    @router.post(
        "/{check_id}/review",
        response_model=PolicyCheck,
        responses={**responses.UNAUTHORIZED, **responses.UNKNOWN_POLICY_CHECK,
                   **responses.CONFLICT_POLICY_REVIEW, **responses.UNPROCESSABLE_POLICY_REVIEW},
    )
    async def post_policy_review(
        check_id: str, review: PolicyReview, request: Request,
        user: Annotated[User, Depends(kit.current_owner)],
    ) -> PolicyCheck:
        """Accept or dismiss relevant changes of a finished check. Accepting marks the runs whose
        approved report cites that snapshot as `needs_recheck`. The decisions are final."""
        state = request.app.state
        checked = await review_policy_check(
            state.graph, state.db, state.policy_review_lock, check_id, review
        )
        return await check_for_user(state.db, checked, str(user.id))

    return router
