"""Shared parts of the audio job API tests (a fake worker, a small WAV, the app fixture) and the
fake stages they answer with. Needs soundfile (the upload is validated for real)."""

import asyncio
import io
import itertools
import threading
import time
from contextlib import ExitStack

import numpy as np
import pytest
from conftest import CODE, EMAIL, SECRET, VALID, sign_in
from fastapi.testclient import TestClient

sf = pytest.importorskip("soundfile")

from music_rights_agent.api.main import create_app  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402
from music_rights_agent.schemas.audio import (  # noqa: E402
    AUDIO_NOTE,
    AudioSimilarity,
    SimilarityHit,
)
from music_rights_agent.schemas.audio_check import (  # noqa: E402
    DetectorRates,
    DetectorStage,
    LandmarkHint,
    LandmarkStage,
    ReferenceInfo,
    StyleStage,
)

REFERENCE = ReferenceInfo(
    id="fma-1", title="Drunk", artist="Chamomile", license="CC-BY 3.0", url="http://x.test/drunk"
)


def stage_b(score: int = 30) -> LandmarkStage:
    return LandmarkStage(status="done", query_seconds=200, seconds=0.5, hints=[LandmarkHint(
        reference=REFERENCE, score=score, query_start_s=10, query_end_s=40,
        reference_start_s=5, reference_end_s=35, offset_s=-5)])


def stage_g() -> StyleStage:
    top = SimilarityHit(title="T", artist="A", license="CC0 1.0", url="http://x.test", score=0.95,
                        band="low")
    return StyleStage(status="done", similarity=AudioSimilarity(
        hits=[top], model="m", reference_count=30, top_band="low", note=AUDIO_NOTE))


class FakeWorker:
    """Answers B and G. `gate` holds the job until the test sets it; `error` breaks the job."""

    stages = ["B", "G"]

    def __init__(self, gate: threading.Event | None = None, error: Exception | None = None):
        self.gate, self.error, self.received = gate, error, []

    async def check(self, data: bytes):
        self.received.append(data)
        while self.gate is not None and not self.gate.is_set():
            await asyncio.sleep(0.01)
        yield stage_b()
        if self.error:
            raise self.error
        yield stage_g()


def stage_f() -> DetectorStage:
    rates = DetectorRates(
        evaluation="frozen eval, held-out", human_tracks=688, human_flagged=2,
        false_positive_rate=0.0029, false_positive_upper95=0.0085, ai_tracks=97, ai_detected=3,
        detection_rate=0.03, detection_lower95=0.006,
    )
    return DetectorStage(
        status="done", score=0.91, flagged=True, threshold=0.8, window_start_s=0,
        window_end_s=120, track_seconds=200, rates=rates, model_revision="sonics@094b32a",
    )


class WithDetector(FakeWorker):
    stages = ["B", "F", "G"]

    async def check(self, data: bytes):
        yield stage_b()
        yield stage_f()
        yield stage_g()


def wav(seconds: float = 12, rate: int = 8000) -> bytes:
    noise = np.random.default_rng(1).uniform(-0.5, 0.5, int(seconds * rate)).astype(np.float32)
    buffer = io.BytesIO()
    sf.write(buffer, noise, rate, format="WAV")
    return buffer.getvalue()


class Apps:
    """Builds apps with their own Settings (temp data_dir -> temp app.db) and closes them. Each
    test module wraps it in its own `make_app` fixture (importing a fixture would shadow it)."""

    def __init__(self, tmp_path) -> None:
        self.tmp_path, self.stack, self.count = tmp_path, ExitStack(), itertools.count()

    def build(
        self, worker: FakeWorker | None = None, user: str | None = EMAIL, **settings
    ) -> TestClient:
        """`user`: the address of the signed-in account (None: nobody is signed in)."""
        values = {"access_code": CODE, "auth_secret": SECRET,
                  "data_dir": self.tmp_path / f"app{next(self.count)}",
                  "rate_limit_api": "1000/minute", "rate_limit_audio": "1000/hour",
                  "rate_limit_login": "1000/minute", "rate_limit_register": "1000/hour",
                  "audio_mode": "check", **settings}
        app = create_app(Settings(_env_file=None, **values), worker or FakeWorker())
        client = self.stack.enter_context(TestClient(app))
        if user is not None:
            sign_in(client, user)
        return client

    def close(self) -> None:
        self.stack.close()


def new_run(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def upload(client, run_id: str, data: bytes | None = None, **kwargs):
    files = {"file": ("a.wav", data or wav(), "audio/wav")}
    return client.post(f"/runs/{run_id}/audio-jobs", files=files, **kwargs)


def job_of(client, run_id: str, job_id: str) -> dict:
    return client.get(f"/runs/{run_id}/audio-jobs/{job_id}").json()


def wait_for(client, run_id: str, job_id: str, *statuses: str) -> dict:
    deadline = time.time() + 5
    while time.time() < deadline:
        job = job_of(client, run_id, job_id)
        if job["status"] in statuses:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job is still {job['status']}")


