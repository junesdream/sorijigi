"""POST /runs/{run_id}/audio-info (AUDIO_MODE=light): an uploaded track -> its duration, format
and tags, read with mutagen. No similarity check: that needs AUDIO_MODE=full.

The upload is read with a hard cap (api/uploads.py) and handled in memory; the audio itself is
never stored (so there is no file to delete), only the properties that were read.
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
from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.audio.metadata import read_audio_info
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AudioFileInfo
from music_rights_agent.storage.runs import set_audio_info


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """Router with the light-mode route (it shares RATE_LIMIT_AUDIO with the full-mode one)."""
    router = APIRouter(prefix="/runs", tags=["audio"])

    @router.post(
        "/{run_id}/audio-info",
        response_model=AudioFileInfo,
        openapi_extra={"requestBody": {"required": True, "content": MULTIPART_BODY}},
        responses={
            **responses.UNAUTHORIZED, **responses.AUDIO_INFO_NOT_FOUND,
            **responses.AUDIO_INFO_CONFLICT, **responses.AUDIO_TOO_LARGE,
            **responses.AUDIO_UNSUPPORTED, **responses.AUDIO_INFO_UNPROCESSABLE,
            **responses.RATE_LIMITED,
        },
    )
    @limiter.limit(settings.rate_limit_audio)  # per user; needs the `request` argument
    async def post_audio_info(
        request: Request, run_id: str, user: Annotated[User, Depends(kit.current_owner)]
    ):
        if settings.audio_mode != "light":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "audio_disabled")
        db = request.app.state.db
        run = await owned_run(request, run_id, user)  # the audio result belongs to the run
        if run["status"] in FINISHED:
            raise HTTPException(status.HTTP_409_CONFLICT, "run_finished")
        if run["audio_info_json"]:
            raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
        data = await read_audio_file(request, settings)
        if isinstance(data, JSONResponse):
            return data
        try:
            info = await run_in_threadpool(read_audio_info, data, settings.audio_max_bytes)
        except AudioValidationError as exc:
            return audio_error(exc.code, exc.message)
        # The note is a constant of the schema, so it is not stored (its wording may change).
        if not await set_audio_info(db, run_id, info.model_dump_json(exclude={"note"})):
            raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
        return info

    return router
