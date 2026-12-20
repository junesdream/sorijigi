"""Routes of an existing run (POST /runs is in run_create.py). Thin: logic lives in services.

Every route here is the signed-in user's own: a run of another user answers 404 like an unknown
one (api/owner.py).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sse_starlette import EventSourceResponse

from music_rights_agent.api import responses
from music_rights_agent.api.budget import ensure_start_budget
from music_rights_agent.api.owner import owned_run
from music_rights_agent.api.review import submit_review
from music_rights_agent.api.run_list import build_run_list
from music_rights_agent.api.run_view import build_run_view
from music_rights_agent.api.streaming import run_events
from music_rights_agent.api.upload_pack import get_upload_pack
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.review import ReviewDecision
from music_rights_agent.schemas.run import RunList, RunStatus, RunView
from music_rights_agent.schemas.upload_pack import UploadPack
from music_rights_agent.storage.audio_jobs import latest_audio_job
from music_rights_agent.storage.rechecks import list_rechecks


def create_router(kit: AuthKit) -> APIRouter:
    router = APIRouter(prefix="/runs", tags=["runs"])
    owner = Depends(kit.current_owner)  # resolved once per request, also by the router guard

    @router.get("", response_model=RunList, responses={**responses.UNAUTHORIZED})
    async def list_run_history(
        request: Request,
        user: Annotated[User, owner],
        limit: Annotated[int, Query(ge=1, le=100, description="Runs per page.")] = 20,
        offset: Annotated[int, Query(ge=0, description="Runs to skip (newest first).")] = 0,
        run_status: Annotated[
            RunStatus | None, Query(alias="status", description="Only this status.")
        ] = None,
    ) -> RunList:
        """The signed-in user's run history, newest first: title, artist, status, a verdict per
        check and the cost. Nobody sees the runs of somebody else."""
        state = request.app.state
        return await build_run_list(
            state.graph, state.db, state.settings, str(user.id), limit, offset, run_status
        )

    @router.get(
        "/{run_id}", response_model=RunView,
        responses={**responses.UNAUTHORIZED, **responses.NOT_FOUND},
    )
    async def get_run_view(run_id: str, request: Request, user: Annotated[User, owner]) -> RunView:
        run = await owned_run(request, run_id, user)
        state = request.app.state
        rechecks = await list_rechecks(state.db, run_id)  # marked by an accepted policy change
        job = await latest_audio_job(state.db, run_id)  # the audio check, if there is one
        return await build_run_view(state.graph, run, state.settings, rechecks, job)

    @router.post(
        "/{run_id}/review", response_model=Report,
        responses={**responses.UNAUTHORIZED, **responses.NOT_FOUND, **responses.CONFLICT_REVIEW,
                   **responses.UNPROCESSABLE_REVIEW},
    )
    async def post_review(
        run_id: str, decision: ReviewDecision, request: Request, user: Annotated[User, owner]
    ) -> Report:
        run = await owned_run(request, run_id, user)
        state = request.app.state
        return await submit_review(state.graph, state.db, state.active_runs, run, decision)

    @router.post(
        "/{run_id}/upload-pack", response_model=UploadPack,
        responses={**responses.UNAUTHORIZED, **responses.NOT_FOUND, **responses.CONFLICT_PACK,
                   **responses.RATE_LIMITED_PACK, **responses.BAD_GATEWAY_PACK},
    )
    async def post_upload_pack(
        run_id: str, request: Request, user: Annotated[User, owner]
    ) -> UploadPack:
        """Disclosure text and upload checklist per chosen platform, from the approved report."""
        run = await owned_run(request, run_id, user)
        state = request.app.state
        return await get_upload_pack(
            state.graph, state.db, state.settings, state.pack_active, run
        )

    @router.get(
        "/{run_id}/stream",
        response_class=responses.EventStreamDoc,
        responses={
            **responses.json_errors(
                responses.UNAUTHORIZED, responses.NOT_FOUND, responses.CONFLICT_STREAM,
                responses.RATE_LIMITED_STREAM,
            ),
            **responses.SSE_STREAM,
        },
    )
    async def stream_run(
        run_id: str, request: Request, user: Annotated[User, owner]
    ) -> EventSourceResponse:
        state = request.app.state
        run = await owned_run(request, run_id, user)
        if run_id in state.active_runs:
            raise HTTPException(status.HTTP_409_CONFLICT, "this run is already streaming")
        await ensure_start_budget(state.db, state.settings, run)  # 429: run not started yet
        # Early check for a clean 409 only; the generator claims the id when it really starts.
        return EventSourceResponse(run_events(state.graph, state.db, state.active_runs, run))

    return router
