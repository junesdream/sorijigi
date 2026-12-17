"""POST /runs/{run_id}/audio (AUDIO_MODE=full): an uploaded track -> the most similar licensed
references (a hint).

The upload is read with a hard cap (api/uploads.py) and handled in memory; the audio itself is
never stored, only the similarity result.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.audio_upload import (
    FINISHED,
    MULTIPART_BODY,
    audio_error,
    read_audio_file,
)
from music_rights_agent.api.owner import owned_run
from music_rights_agent.audio.bands import with_bands
from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AudioSimilarity
from music_rights_agent.storage.runs import set_audio

RETRY_AFTER_S = 30  # how long a client should wait when another analysis is running


def _analyse(data: bytes) -> AudioSimilarity:
    """Validate and compare (blocking, runs in a worker thread). The audio packages are imported
    here, so nothing of them is loaded unless AUDIO_MODE is full."""
    from music_rights_agent.audio.similarity import find_similar

    return find_similar(data, 3)


def _unavailable(code: str, message: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    return JSONResponse(
        {"detail": message, "code": code}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        headers=headers,
    )


def _busy() -> JSONResponse:
    return _unavailable(
        "audio_busy", "Another track is being analysed. Please try again shortly.", RETRY_AFTER_S
    )


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """Router with the audio route (its rate limit comes from the settings)."""
    router = APIRouter(prefix="/runs", tags=["audio"])

    @router.post(
        "/{run_id}/audio",
        response_model=AudioSimilarity,
        openapi_extra={"requestBody": {"required": True, "content": MULTIPART_BODY}},
        responses={
            **responses.UNAUTHORIZED, **responses.AUDIO_NOT_FOUND, **responses.AUDIO_CONFLICT,
            **responses.AUDIO_TOO_LARGE, **responses.AUDIO_UNSUPPORTED,
            **responses.AUDIO_UNPROCESSABLE, **responses.RATE_LIMITED,
            **responses.AUDIO_UNAVAILABLE,
        },
    )
    @limiter.limit(settings.rate_limit_audio)  # per user; needs the `request` argument
    async def post_audio(
        request: Request, run_id: str, user: Annotated[User, Depends(kit.current_owner)]
    ):
        if settings.audio_mode != "full":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "audio_disabled")
        state = request.app.state
        run = await owned_run(request, run_id, user)  # the audio result belongs to the run
        if run["status"] in FINISHED:
            raise HTTPException(status.HTTP_409_CONFLICT, "run_finished")
        if run["audio_json"] or run_id in state.audio_active:
            raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
        if state.audio_lock.locked():  # fail fast instead of queueing (before any reading)
            return _busy()
        state.audio_active.add(run_id)  # no await since the check: one analysis per run
        try:
            data = await read_audio_file(request, settings)
            if isinstance(data, JSONResponse):
                return data
            if state.audio_lock.locked():  # someone else started while the body was read
                return _busy()
            await state.audio_lock.acquire()  # free: returns at once, no other task can slip in
            try:  # one analysis at a time (CPU, RAM)
                analysed = await run_in_threadpool(_analyse, data)
            finally:
                state.audio_lock.release()
            result = with_bands(analysed, settings)  # the limits of this app, not of the worker
            if not await set_audio(state.db, run_id, result.model_dump_json()):
                raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
            return result
        except AudioValidationError as exc:
            return audio_error(exc.code, exc.message)
        except ModuleNotFoundError:  # AUDIO_MODE=full, but the `audio` extra is missing
            return _unavailable("audio_unavailable", "Audio similarity is not installed.")
        finally:
            state.audio_active.discard(run_id)

    return router
