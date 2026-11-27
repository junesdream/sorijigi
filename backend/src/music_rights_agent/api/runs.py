"""Run routes. Thin: validation by Pydantic, persistence in storage/runs.py."""

from uuid import uuid4

from fastapi import APIRouter, Request, status

from music_rights_agent.schemas.run import RunCreated, RunStatus
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.storage.runs import create_run

router = APIRouter(prefix="/runs", tags=["runs"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=RunCreated)
async def post_run(track: TrackInput, request: Request) -> RunCreated:
    run_id = uuid4().hex  # also the LangGraph thread_id
    await create_run(request.app.state.db, run_id, track.model_dump_json())
    return RunCreated(run_id=run_id, status=RunStatus.CREATED)
