"""POST /runs/{run_id}/audio: an uploaded track -> the most similar licensed references (a hint).

The upload is read with a hard cap and handled in memory; the audio itself is never stored, only
the similarity result. The cap has to be applied while reading the request: FastAPI would parse a
`UploadFile` parameter (and spool it to disk) BEFORE the route runs, so the body is read here.
"""

from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from slowapi import Limiter
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from music_rights_agent.api import responses
from music_rights_agent.audio.bands import with_bands
from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AudioSimilarity
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.runs import get_run, set_audio

MULTIPART_OVERHEAD = 1024 * 1024  # boundaries and headers around the file in the request body
HTTP_STATUS = {"too_large": 413, "unsupported_format": 415}  # everything else: 422
RETRY_AFTER_S = 30  # how long a client should wait when another analysis is running
FINISHED = {RunStatus.DONE.value, RunStatus.ERROR.value}


def _analyse(data: bytes) -> AudioSimilarity:
    """Validate and compare (blocking, runs in a worker thread). The audio packages are imported
    here, so nothing of them is loaded while AUDIO_ENABLED is false."""
    from music_rights_agent.audio.similarity import find_similar

    return find_similar(data, 3)


def _error(code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"detail": message, "code": code}, status_code=HTTP_STATUS.get(code, 422)
    )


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


async def _chunks(body: bytes) -> AsyncIterator[bytes]:
    yield body


async def _read_body(request: Request, limit: int) -> bytes | None:
    """The request body, or None as soon as it exceeds `limit` bytes."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return None  # rejected early, nothing is read
    parts, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            return None
        parts.append(chunk)
    return b"".join(parts)


async def _read_file(request: Request, settings: Settings) -> bytes | JSONResponse:
    """At most AUDIO_MAX_BYTES + 1 bytes of the `file` field, or the error response."""
    body = await _read_body(request, settings.audio_max_bytes + MULTIPART_OVERHEAD)
    if body is None:
        return _error("too_large", f"The upload is larger than {settings.audio_max_bytes} bytes.")
    try:
        form = await MultiPartParser(
            request.headers, _chunks(body), max_files=1, max_fields=1
        ).parse()
    except (MultiPartException, AssertionError, KeyError):
        return _error("unreadable", "Expected a multipart/form-data upload with a `file` field.")
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            return _error("unreadable", "The multipart field `file` is missing.")
        return await upload.read(settings.audio_max_bytes + 1)
    finally:
        await form.close()  # closes the spooled upload file(s)


def create_router(limiter: Limiter, settings: Settings) -> APIRouter:
    """Router with the audio route (its rate limit comes from the settings)."""
    router = APIRouter(prefix="/runs", tags=["audio"])
    multipart = {"multipart/form-data": {"schema": {
        "type": "object",
        "properties": {"file": {"type": "string", "format": "binary"}},
        "required": ["file"],
    }}}

    @router.post(
        "/{run_id}/audio",
        response_model=AudioSimilarity,
        openapi_extra={"requestBody": {"required": True, "content": multipart}},
        responses={
            **responses.UNAUTHORIZED, **responses.AUDIO_NOT_FOUND, **responses.AUDIO_CONFLICT,
            **responses.AUDIO_TOO_LARGE, **responses.AUDIO_UNSUPPORTED,
            **responses.AUDIO_UNPROCESSABLE, **responses.RATE_LIMITED,
            **responses.AUDIO_UNAVAILABLE,
        },
    )
    @limiter.limit(settings.rate_limit_audio)  # needs the `request` argument
    async def post_audio(request: Request, run_id: str):
        if not settings.audio_enabled:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "audio_disabled")
        state = request.app.state
        run = await get_run(state.db, run_id)
        if run is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown run")
        if run["status"] in FINISHED:
            raise HTTPException(status.HTTP_409_CONFLICT, "run_finished")
        if run["audio_json"] or run_id in state.audio_active:
            raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
        if state.audio_lock.locked():  # fail fast instead of queueing (before any reading)
            return _busy()
        state.audio_active.add(run_id)  # no await since the check: one analysis per run
        try:
            data = await _read_file(request, settings)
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
            return _error(exc.code, exc.message)
        except ModuleNotFoundError:  # AUDIO_ENABLED, but the `audio` extra is missing
            return _unavailable("audio_unavailable", "Audio similarity is not installed.")
        finally:
            state.audio_active.discard(run_id)

    return router
