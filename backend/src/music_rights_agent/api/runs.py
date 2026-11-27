"""Run routes. Thin: validation by Pydantic, persistence in storage/runs.py."""

from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from sse_starlette import EventSourceResponse

from music_rights_agent.api.review import submit_review
from music_rights_agent.api.run_view import build_run_view
from music_rights_agent.api.streaming import run_events
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.review import ReviewDecision
from music_rights_agent.schemas.run import RunCreated, RunStatus, RunView
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import create_run, get_run

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=RunCreated)
async def post_run(track: TrackInput, request: Request) -> RunCreated:
    run_id = uuid4().hex  # also the LangGraph thread_id
    await create_run(request.app.state.db, run_id, track.model_dump_json())
    return RunCreated(run_id=run_id, status=RunStatus.CREATED)


async def _existing_run(request: Request, run_id: str) -> dict:
    run = await get_run(request.app.state.db, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown run")
    return run


@router.get("/{run_id}", response_model=RunView)
async def get_run_view(run_id: str, request: Request) -> RunView:
    return await build_run_view(request.app.state.graph, await _existing_run(request, run_id))


@router.post("/{run_id}/review", response_model=Report)
async def post_review(run_id: str, decision: ReviewDecision, request: Request) -> Report:
    run = await _existing_run(request, run_id)
    state = request.app.state
    return await submit_review(state.graph, state.db, state.active_runs, run, decision)


@router.get("/{run_id}/stream")
async def stream_run(run_id: str, request: Request) -> EventSourceResponse:
    state = request.app.state
    run = await _existing_run(request, run_id)
    if run_id in state.active_runs:
        raise HTTPException(status.HTTP_409_CONFLICT, "this run is already streaming")
    # Early check for a clean 409 only; the generator claims the id when it really starts.
    return EventSourceResponse(run_events(state.graph, state.db, state.active_runs, run))
