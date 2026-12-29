"""ModalWorker: the AudioWorker that runs the audio stages on Modal (docs/design/deploy_plan.md).

The backend POSTs the bytes of one upload to a Modal **Server** (`modal_audio/server.py`) and reads
the stage results back as they finish. Servers have zero data retention (the payload is never
written to disk, docs/design/audio_licences.md, section 4); a Modal Function (`.remote`, `.spawn`)
keeps its inputs for up to 7 days, which is why none is used.

Wire format, shared with `audio/remote_server.py`:

    POST {url}/check    body: the raw audio bytes (application/octet-stream)
                        header: Authorization: Bearer <Modal proxy token>  (checked by Modal)
    200 application/x-ndjson: one JSON `StageResult` per line, each when its stage is done

The results are raw (no bands: the backend adds them on every read, audio/check_bands.py).

A Server does not queue: with no container running, the proxy answers 503 until one has started
(cold start: the container starts and the models load, tens of seconds); a busy one answers 429.
Both, and a connection that is not up yet, are retried until `cold_start_s` is used up. Once the
stream has started nothing is retried (that would run the stages twice and duplicate results).

A worker never raises out of `check`, keeps no audio and logs none: a failure becomes one
`failed` stage per stage that did not answer, with a fixed sentence (never an exception text: it
could name a URL; never a header: it holds the token). Stages the remote does not run are
`unavailable`.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
from pydantic import TypeAdapter, ValidationError

from music_rights_agent.audio.constants import AUDIO_STAGE_TIMEOUT_S
from music_rights_agent.audio.worker import RESULT_TYPES
from music_rights_agent.schemas.audio_check import StageId, StageResult

log = logging.getLogger(__name__)

CHECK_PATH = "/check"
NDJSON = "application/x-ndjson"
RESULT = TypeAdapter(StageResult)
COLD_START_STATUSES = frozenset({429, 502, 503, 504})  # not ready or busy: try again
RETRY_DELAY_S = 5.0


class RemoteError(Exception):
    """The remote could not be used. `reason` is a fixed sentence that is safe to show."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ModalWorker:
    """Runs the stages on a Modal Server, one request per upload."""

    def __init__(
        self,
        url: str,
        token: str,
        stages: list[StageId],
        *,
        cold_start_s: float = 120.0,
        stage_timeout_s: float = AUDIO_STAGE_TIMEOUT_S,
        client: httpx.AsyncClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """`stages` are the ones the Server is deployed to run, in the order it answers.
        `client` (tests) replaces the HTTP client; it must already point at the Server."""
        self._stages = list(stages)
        self._cold_start_s = cold_start_s
        self._sleep = sleep
        # No read data for `stage_timeout_s` (a stage that is silent longer than its own limit)
        # ends the request; the upload itself may take a while to send.
        self._client = client or httpx.AsyncClient(
            base_url=url.rstrip("/"),
            timeout=httpx.Timeout(10.0, read=stage_timeout_s, write=120.0),
        )
        self._headers = {
            "Authorization": f"Bearer {token}",  # never logged: not part of any message here
            "Content-Type": "application/octet-stream",
            "Accept": NDJSON,
        }

    @property
    def stages(self) -> list[StageId]:
        return list(self._stages)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def check(self, data: bytes) -> AsyncIterator[StageResult]:
        started = time.time()
        answered: set[str] = set()
        reason = ""
        try:
            async for result in self._results(data):
                if result.stage in self._stages and result.stage not in answered:
                    answered.add(result.stage)  # anything else is not ours to show
                    yield result
        except RemoteError as exc:
            reason = exc.reason
        except Exception as exc:  # a broken connection, a timeout: the type only, no message
            log.warning("audio worker (modal): request failed (%s)", type(exc).__name__)
            reason = "The audio worker did not answer."
        seconds = round(time.time() - started, 2)
        for stage in self._stages:
            if stage not in answered:
                yield self._missing(stage, reason, seconds)

    @staticmethod
    def _missing(stage: StageId, reason: str, seconds: float) -> StageResult:
        if reason:
            return RESULT_TYPES[stage](status="failed", reason=reason, seconds=seconds)
        return RESULT_TYPES[stage](
            status="unavailable", reason="The audio worker does not run this stage.",
            seconds=seconds,
        )

    async def _results(self, data: bytes) -> AsyncIterator[StageResult]:
        loop = asyncio.get_running_loop()
        give_up = loop.time() + self._cold_start_s
        while True:
            status: int | None = None
            try:
                async with self._client.stream(
                    "POST", CHECK_PATH, content=data, headers=self._headers
                ) as response:
                    if response.status_code == httpx.codes.OK:
                        async for line in response.aiter_lines():
                            if line.strip():
                                yield self._parse(line)
                        return
                    status = response.status_code
            except (httpx.ConnectError, httpx.ConnectTimeout):
                status = None  # the Server is not reachable yet
            if status is not None and status not in COLD_START_STATUSES:
                raise RemoteError(self._refused(status))
            if loop.time() >= give_up:
                raise RemoteError(
                    "The audio worker is busy." if status == httpx.codes.TOO_MANY_REQUESTS
                    else "The audio worker did not start in time."
                )
            await self._sleep(min(RETRY_DELAY_S, max(give_up - loop.time(), 0.0)))

    @staticmethod
    def _parse(line: str) -> StageResult:
        try:
            return RESULT.validate_json(line)
        except ValidationError:  # the details could echo the payload of a stage: not kept
            raise RemoteError("The audio worker sent an answer this server cannot read.") from None

    @staticmethod
    def _refused(status: int) -> str:
        if status in (401, 403):
            return f"The audio worker did not accept the credentials (HTTP {status})."
        return f"The audio worker refused the request (HTTP {status})."
