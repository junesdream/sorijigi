"""The audio check job API (AUDIO_MODE=check): upload -> job, then poll its status and results.

    POST /runs/{run_id}/audio-jobs            multipart `file`  ->  202, the job (queued)
    GET  /runs/{run_id}/audio-jobs/{job_id}                      ->  the job and its results so far

The upload is read with a hard cap, validated, and handed to a worker (audio/worker.py) in a
background task; the audio lives only in memory for the job and is never stored, only the stage
results are (storage/audio_jobs.py). One job runs at a time and a few may wait; a job beyond
that is refused with 503 and Retry-After (nothing is queued without a limit). The worker is the
seam: this file does not know whether its stages run here or elsewhere.

Both routes are the signed-in user's own: a run (and so its jobs) of another user answers 404
like an unknown one, and the upload limit is per user (api/owner.py).
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime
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
from music_rights_agent.audio.check_bands import banded_job
from music_rights_agent.audio.constants import AUDIO_JOB_QUEUE
from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.audio.worker import AudioWorker, LocalWorker
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import AudioJob
from music_rights_agent.storage.audio_jobs import (
    get_audio_job,
    insert_audio_job,
    latest_audio_job,
    update_audio_job,
)

log = logging.getLogger(__name__)
RETRY_AFTER_S = 60  # how long a client should wait when the worker and its queue are full


def _unavailable(code: str, message: str, retry_after: int | None = None) -> JSONResponse:
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    return JSONResponse(
        {"detail": message, "code": code}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        headers=headers,
    )


async def run_job(state, worker: AudioWorker, job: AudioJob, data: bytes) -> None:
    """Run one job in the background: wait for the worker's turn, store each stage result as it
    arrives, and always leave the job done or failed. `data` (the upload) is dropped at the end."""
    try:
        async with state.audio_lock:  # one job at a time on this machine
            job = job.model_copy(update={"status": "running"})
            await update_audio_job(state.db, job)
            async for result in worker.check(data):
                job = job.model_copy(update={"stages": [*job.stages, result]})
                await update_audio_job(state.db, job)
        job = job.model_copy(update={"status": "done", "finished_at": datetime.now(UTC)})
    except asyncio.CancelledError:  # shutdown: the database may close next, so only mark and stop
        job = job.model_copy(update={"status": "failed", "error": "The server was stopping."})
        raise
    except Exception:
        log.exception("audio job %s failed", job.job_id)
        job = job.model_copy(update={
            "status": "failed", "error": "The audio check failed.", "finished_at": datetime.now(UTC)
        })
    finally:
        del data
        state.audio_active.discard(job.run_id)
        try:
            await asyncio.shield(update_audio_job(state.db, job))
        except Exception:  # the connection is gone (shutdown): startup fails the job later
            log.warning("audio job %s: final state not stored", job.job_id)


def create_router(
    kit: AuthKit, limiter: Limiter, settings: Settings, worker: AudioWorker | None = None
) -> APIRouter:
    """Router of the job API. `worker` defaults to the local one, made on the first upload
    (it imports the audio extra); a test or a remote worker passes its own."""
    router = APIRouter(prefix="/runs", tags=["audio"])
    held: dict[str, AudioWorker] = {} if worker is None else {"worker": worker}

    @router.post(
        "/{run_id}/audio-jobs",
        response_model=AudioJob,
        status_code=status.HTTP_202_ACCEPTED,
        openapi_extra={"requestBody": {"required": True, "content": MULTIPART_BODY}},
        responses={
            **responses.UNAUTHORIZED, **responses.AUDIO_JOB_NOT_FOUND,
            **responses.AUDIO_JOB_CONFLICT, **responses.AUDIO_TOO_LARGE,
            **responses.AUDIO_UNSUPPORTED, **responses.AUDIO_UNPROCESSABLE,
            **responses.RATE_LIMITED, **responses.AUDIO_UNAVAILABLE,
        },
    )
    @limiter.limit(settings.rate_limit_audio)  # per user; needs the `request` argument
    async def post_audio_job(
        request: Request, run_id: str, user: Annotated[User, Depends(kit.current_owner)]
    ):
        if settings.audio_mode != "check":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "audio_disabled")
        state = request.app.state
        run = await owned_run(request, run_id, user)
        if run["status"] in FINISHED:
            raise HTTPException(status.HTTP_409_CONFLICT, "run_finished")
        previous = await latest_audio_job(state.db, run_id)
        if run_id in state.audio_active or (previous and previous.status != "failed"):
            raise HTTPException(status.HTTP_409_CONFLICT, "audio_already_analysed")
        if len(state.audio_active) > AUDIO_JOB_QUEUE:  # one running plus the waiting ones
            return _unavailable(
                "audio_busy", "Other tracks are being checked. Please try again shortly.",
                RETRY_AFTER_S,
            )
        state.audio_active.add(run_id)  # no await since the checks: one job per run, bounded
        handed_over = False
        try:
            data = await read_audio_file(request, settings)
            if isinstance(data, JSONResponse):
                return data
            from music_rights_agent.audio.validation import validate_upload

            await run_in_threadpool(validate_upload, data, settings)
            if "worker" not in held:
                # off the event loop: the first worker may start the MPS probe (AUDIO_STEMS=auto)
                held["worker"] = await run_in_threadpool(LocalWorker, settings)
            job = AudioJob(
                job_id=uuid.uuid4().hex, run_id=run_id, status="queued",
                created_at=datetime.now(UTC), expected_stages=held["worker"].stages,
            )
            await insert_audio_job(state.db, job)
            task = asyncio.create_task(run_job(state, held["worker"], job, data))
            state.audio_tasks.add(task)
            task.add_done_callback(state.audio_tasks.discard)
            handed_over = True  # the task now owns the run's slot
            return job
        except AudioValidationError as exc:
            return audio_error(exc.code, exc.message)
        except ModuleNotFoundError:  # AUDIO_MODE=check, but the `audio` extra is missing
            return _unavailable("audio_unavailable", "Audio check is not installed.")
        finally:
            if not handed_over:
                state.audio_active.discard(run_id)

    @router.get(
        "/{run_id}/audio-jobs/{job_id}",
        response_model=AudioJob,
        responses={**responses.UNAUTHORIZED, **responses.AUDIO_JOB_NOT_FOUND},
    )
    async def get_audio_job_route(
        request: Request, run_id: str, job_id: str,
        user: Annotated[User, Depends(kit.current_owner)],
    ):
        if settings.audio_mode != "check":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "audio_disabled")
        await owned_run(request, run_id, user)  # a job is its run's: 404 for somebody else's
        job = await get_audio_job(request.app.state.db, job_id)
        if job is None or job.run_id != run_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown job")
        return banded_job(job, settings)

    return router
