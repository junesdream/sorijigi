"""The HTTP app that runs inside the Modal Server (`modal_audio/server.py`): the other end of
`ModalWorker` (audio/modal_worker.py), with the same wire format.

    GET  /health   -> {"stages": [...]}   (what this server runs; for a person with curl)
    POST /check    -> 200 application/x-ndjson, one `StageResult` per line when its stage is done

It wraps a worker (the `LocalWorker` of the container) and streams its results. Modal's proxy
checks the proxy token before a request gets here, so this app has no login of its own: never
start it on a public port without that proxy.

No audio is kept: the upload is read into memory with a size cap, handed to the worker and
dropped when the response is finished. Nothing here logs a body, and uvicorn's access log is off
(`modal_audio/server.py`): on a Server, stdout and stderr are kept as container logs.
"""

from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from music_rights_agent.audio.modal_worker import CHECK_PATH, NDJSON
from music_rights_agent.audio.worker import AudioWorker


def create_remote_app(worker: AudioWorker, max_bytes: int) -> FastAPI:
    """The app around one worker. `max_bytes` is the upload limit (the backend has checked it
    already; this is the second lock)."""
    app = FastAPI(title="audio worker", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    async def health() -> dict[str, list[str]]:
        return {"stages": list(worker.stages)}

    @app.post(CHECK_PATH)
    async def check(request: Request):
        chunks: list[bytes] = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > max_bytes:
                return JSONResponse({"detail": "too_large"}, 413)
            chunks.append(chunk)
        data = b"".join(chunks)
        del chunks
        if not data:
            return JSONResponse({"detail": "empty"}, 400)

        async def lines() -> AsyncIterator[str]:
            async for result in worker.check(data):
                yield result.model_dump_json() + "\n"

        return StreamingResponse(
            lines(), media_type=NDJSON,
            headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
        )

    return app


def build_app() -> FastAPI:
    """For `uvicorn --factory`: the app of this container, from its environment (the Modal
    secret and the `env` of the Server), with the local worker."""
    from music_rights_agent.audio.worker import LocalWorker
    from music_rights_agent.config import get_settings

    settings = get_settings()
    return create_remote_app(LocalWorker(settings), settings.audio_max_bytes)
