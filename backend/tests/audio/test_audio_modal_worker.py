"""ModalWorker against fakes of the Modal Server: no network, no model, no audio extra.

Two fakes: `create_remote_app` (the real server app around a scripted worker, reached through an
ASGI transport) for the whole wire format, and `httpx.MockTransport` where a test needs to script
what the server says (cold start, refusals, a broken stream).
"""

import asyncio

import httpx
import pytest
from pydantic import SecretStr

from music_rights_agent.audio.modal_worker import CHECK_PATH, ModalWorker
from music_rights_agent.audio.remote_server import create_remote_app
from music_rights_agent.audio.worker_factory import parse_stages, remote_worker
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio import AUDIO_NOTE, AudioSimilarity, SimilarityHit
from music_rights_agent.schemas.audio_check import (
    DetectorStage,
    LandmarkHint,
    LandmarkStage,
    ReferenceInfo,
    StageResult,
    StyleStage,
)

TOKEN = "wk-id123.ws-secret456"
URL = "https://workspace--sorijigi-audio-server.modal.run"
REFERENCE = ReferenceInfo(
    id="fma-1", title="Drunk", artist="Chamomile", license="CC-BY 3.0", url="http://x.test/drunk"
)


def stage_b() -> LandmarkStage:
    hint = LandmarkHint(
        reference=REFERENCE, score=30, query_start_s=10, query_end_s=40, reference_start_s=5,
        reference_end_s=35, offset_s=-5,
    )
    return LandmarkStage(status="done", query_seconds=200, seconds=0.5, hints=[hint])


def stage_g() -> StyleStage:
    top = SimilarityHit(
        title="T", artist="A", license="CC0 1.0", url="http://x.test", score=0.95, band="low"
    )
    similarity = AudioSimilarity(
        hits=[top], model="m", reference_count=30, top_band="low", note=AUDIO_NOTE
    )
    return StyleStage(status="done", similarity=similarity)


def lines(*results: StageResult) -> str:
    return "".join(result.model_dump_json() + "\n" for result in results)


class ScriptedWorker:
    """The worker inside the fake Server: answers B and G and remembers what it was sent."""

    stages = ["B", "G"]

    def __init__(self) -> None:
        self.received: list[bytes] = []

    async def check(self, data: bytes):
        self.received.append(data)
        yield stage_b()
        yield stage_g()


def worker_on(handler, stages=("B", "G"), **kwargs) -> ModalWorker:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler), base_url=URL, timeout=httpx.Timeout(5.0)
    )

    async def no_sleep(seconds: float) -> None:
        await asyncio.sleep(0)

    return ModalWorker(URL, TOKEN, list(stages), client=client, sleep=no_sleep, **kwargs)


async def collect(worker: ModalWorker, data: bytes = b"audio") -> list[StageResult]:
    return [result async for result in worker.check(data)]


def ndjson(body: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, content=body, headers={"content-type": "application/x-ndjson"})


# ---- the whole wire format against the real server app ------------------------------------

async def test_round_trip_through_the_server_app() -> None:
    remote = ScriptedWorker()
    app = create_remote_app(remote, max_bytes=1000)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL)
    worker = ModalWorker(URL, TOKEN, ["B", "G"], client=client)

    results = await collect(worker, b"the upload")

    assert [r.stage for r in results] == ["B", "G"]
    assert results == [stage_b(), stage_g()]  # raw, as the remote made them
    assert all(r.status == "done" for r in results)
    assert remote.received == [b"the upload"]
    await worker.aclose()


async def test_the_server_app_refuses_what_is_too_large_or_empty() -> None:
    app = create_remote_app(ScriptedWorker(), max_bytes=10)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
        assert (await client.post(CHECK_PATH, content=b"x" * 11)).status_code == 413
        assert (await client.post(CHECK_PATH, content=b"")).status_code == 400
        health = await client.get("/health")
    assert health.json() == {"stages": ["B", "G"]}


async def test_the_token_is_sent_as_a_bearer_and_the_body_is_the_audio() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(auth=request.headers["authorization"], body=request.content,
                    path=request.url.path, host=request.url.host)
        return ndjson(lines(stage_b(), stage_g()))

    await collect(worker_on(handler), b"\x00\x01audio")

    assert seen == {"auth": f"Bearer {TOKEN}", "body": b"\x00\x01audio", "path": CHECK_PATH,
                    "host": "workspace--sorijigi-audio-server.modal.run"}


def test_the_stages_are_the_configured_ones() -> None:
    worker = worker_on(lambda request: ndjson(""), stages=("G", "B", "C"))
    assert worker.stages == ["G", "B", "C"]
    worker.stages.append("F")  # a copy: the worker's list is not changed from outside
    assert worker.stages == ["G", "B", "C"]


# ---- cold start and refusals --------------------------------------------------------------------

async def test_a_cold_server_is_retried_until_it_answers() -> None:
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) < 3:
            return httpx.Response(503)  # no container yet
        return ndjson(lines(stage_b(), stage_g()))

    results = await collect(worker_on(handler))

    assert [r.status for r in results] == ["done", "done"]
    assert len(attempts) == 3


async def test_a_connection_that_is_not_up_yet_is_retried() -> None:
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectError("no route")
        return ndjson(lines(stage_b(), stage_g()))

    results = await collect(worker_on(handler))

    assert [r.status for r in results] == ["done", "done"]
    assert len(attempts) == 2


async def test_a_server_that_never_starts_fails_every_stage_in_time() -> None:
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(503)

    async def short_sleep(seconds: float) -> None:
        await asyncio.sleep(0.01)  # real time passes, so the cold-start budget runs out

    worker = worker_on(handler, cold_start_s=0.05)
    worker._sleep = short_sleep
    results = await collect(worker)

    assert [(r.stage, r.status) for r in results] == [("B", "failed"), ("G", "failed")]
    assert all("did not start in time" in r.reason for r in results)
    assert 2 <= len(attempts) < 50


async def test_a_busy_server_says_so() -> None:
    results = await collect(worker_on(lambda request: httpx.Response(429), cold_start_s=0.0001))

    assert all(r.status == "failed" and r.reason == "The audio worker is busy." for r in results)


@pytest.mark.parametrize("code", [401, 403])
async def test_refused_credentials_are_not_retried(code) -> None:
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(code)

    results = await collect(worker_on(handler))

    assert len(attempts) == 1
    assert all(f"credentials (HTTP {code})" in r.reason for r in results)
    assert TOKEN not in "".join(r.reason for r in results)


async def test_another_error_status_is_not_retried() -> None:
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(500)

    results = await collect(worker_on(handler))

    assert len(attempts) == 1
    assert all(r.status == "failed" and "HTTP 500" in r.reason for r in results)


# ---- what the server sends back ---------------------------------------------------------------

async def test_a_stage_the_server_does_not_run_is_unavailable() -> None:
    results = await collect(worker_on(lambda request: ndjson(lines(stage_b()))))

    assert [(r.stage, r.status) for r in results] == [("B", "done"), ("G", "unavailable")]
    assert results[1].reason == "The audio worker does not run this stage."


async def test_a_stage_that_was_not_asked_for_or_repeats_is_dropped() -> None:
    detector = DetectorStage(status="unavailable", reason="off")
    body = lines(stage_b(), detector, stage_b(), stage_g())

    results = await collect(worker_on(lambda request: ndjson(body)))

    assert [r.stage for r in results] == ["B", "G"]


async def test_a_line_that_cannot_be_read_fails_the_rest_but_keeps_what_came() -> None:
    body = lines(stage_b()) + '{"stage": "G", "status": "done", "secret": "xyz"}\n'

    results = await collect(worker_on(lambda request: ndjson(body)))

    assert [(r.stage, r.status) for r in results] == [("B", "done"), ("G", "failed")]
    assert "cannot read" in results[1].reason
    assert "xyz" not in results[1].reason  # what the server sent is not echoed


async def test_a_stream_that_breaks_is_not_repeated_and_hides_the_exception() -> None:
    attempts = []

    class Breaking(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield lines(stage_b()).encode()
            raise httpx.ReadError(f"boom {TOKEN} /private/path")

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(200, stream=Breaking())

    results = await collect(worker_on(handler))

    assert len(attempts) == 1  # no second request: the stages would run twice
    assert [(r.stage, r.status) for r in results] == [("B", "done"), ("G", "failed")]
    assert results[1].reason == "The audio worker did not answer."
    assert TOKEN not in results[1].reason and "/private" not in results[1].reason


async def test_check_never_raises_and_every_stage_answers_once() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise RuntimeError("unexpected")

    results = await collect(worker_on(handler, stages=("A", "B", "G")))

    assert [(r.stage, r.status) for r in results] == [
        ("A", "failed"), ("B", "failed"), ("G", "failed")
    ]


# ---- the choice of the worker --------------------------------------------------------------------

def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def test_local_is_the_default_and_makes_no_remote_worker() -> None:
    assert settings().audio_worker == "local"
    assert remote_worker(settings()) is None


@pytest.mark.parametrize(
    "values, message",
    [
        ({}, "MODAL_AUDIO_URL"),
        ({"modal_audio_url": "http://x.modal.run", "modal_audio_token": SecretStr("t")},
         "https://"),
        ({"modal_audio_url": URL}, "MODAL_AUDIO_TOKEN"),
        ({"modal_audio_url": URL, "modal_audio_token": SecretStr("t"),
          "modal_audio_stages": "B,X"}, "MODAL_AUDIO_STAGES"),
        ({"modal_audio_url": URL, "modal_audio_token": SecretStr("t"),
          "modal_audio_stages": "B,B"}, "MODAL_AUDIO_STAGES"),
    ],
)
def test_modal_with_incomplete_settings_fails_at_start(values, message) -> None:
    with pytest.raises(ValueError, match=message):
        remote_worker(settings(audio_worker="modal", **values))


async def test_modal_with_complete_settings_makes_the_worker() -> None:
    made = remote_worker(settings(
        audio_worker="modal", modal_audio_url=URL, modal_audio_token=SecretStr(TOKEN),
        modal_audio_stages="b, g,c",
    ))

    assert isinstance(made, ModalWorker)
    assert made.stages == ["B", "G", "C"]
    await made.aclose()


def test_the_token_does_not_show_in_the_settings_repr() -> None:
    shown = repr(settings(modal_audio_token=SecretStr(TOKEN)))

    assert TOKEN not in shown


def test_parse_stages() -> None:
    assert parse_stages("B,G") == ["B", "G"]
    assert parse_stages(" b, g ,d") == ["B", "G", "D"]  # every stage of the schema, D included
    assert parse_stages("a2,B") == ["A2", "B"]
    for wrong in ("", "B,B", "B,X", "E"):  # E is part of D, not a stage of its own
        with pytest.raises(ValueError):
            parse_stages(wrong)
