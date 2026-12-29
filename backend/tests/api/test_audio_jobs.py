"""The audio check job API (AUDIO_MODE=check): upload -> job -> status and results, with a fake
worker standing in for the stages. Needs soundfile (the upload is validated for real)."""

import threading

import pytest
from audio_job_helpers import (
    Apps,
    FakeWorker,
    job_of,
    new_run,
    upload,
    wait_for,
    wav,
)
from conftest import EMAIL, OTHER_EMAIL, sign_in

pytest.importorskip("soundfile")

from music_rights_agent.audio.constants import AUDIO_JOB_QUEUE  # noqa: E402
from music_rights_agent.schemas.audio_check import AUDIO_CHECK_NOTE  # noqa: E402
from music_rights_agent.schemas.run import RunStatus  # noqa: E402
from music_rights_agent.storage.runs import set_status  # noqa: E402


@pytest.fixture
def make_app(tmp_path, calls):  # `calls`: the API conftest's fake checks (no LLM)
    apps = Apps(tmp_path)
    yield apps.build
    apps.close()


# ---- access and modes ----------------------------------------------------------------------------

def test_signed_out_is_401(make_app) -> None:
    client = make_app(user=None)

    assert upload(client, "any").status_code == 401
    assert client.get("/runs/any/audio-jobs/x").status_code == 401


def test_the_jobs_of_a_run_belong_to_its_owner(make_app) -> None:
    client = make_app()
    run_id = new_run(client)
    job_id = upload(client, run_id).json()["job_id"]
    wait_for(client, run_id, job_id, "done")
    sign_in(client, OTHER_EMAIL)

    unknown = {"detail": "unknown run"}  # exactly what a run that does not exist answers
    assert upload(client, run_id).json() == unknown
    assert client.get(f"/runs/{run_id}/audio-jobs/{job_id}").json() == unknown
    assert client.get(f"/runs/{run_id}").json() == unknown  # nor does the run view carry the job
    sign_in(client, EMAIL)
    assert job_of(client, run_id, job_id)["status"] == "done"


@pytest.mark.parametrize("mode", ["off", "light", "full"])
def test_other_modes_have_no_job_api(make_app, mode) -> None:
    client = make_app(audio_mode=mode)
    run_id = new_run(client)

    assert upload(client, run_id).json() == {"detail": "audio_disabled"}
    assert client.get(f"/runs/{run_id}/audio-jobs/x").status_code == 404


def test_health_reports_the_check_mode(make_app) -> None:
    assert make_app().get("/health").json()["audio_mode"] == "check"


def test_health_says_when_audio_excerpts_leave_the_server(make_app) -> None:
    assert make_app().get("/health").json()["audio_excerpts_sent"] is False
    on = make_app(audio_recognition="audd", audd_api_token="t").get("/health").json()
    assert on["audio_excerpts_sent"] is True


def test_unknown_run_and_finished_run(make_app) -> None:
    client = make_app()
    assert upload(client, "nope").json()["detail"] == "unknown run"
    run_id = new_run(client)
    client.portal.call(set_status, client.app.state.db, run_id, RunStatus.DONE)

    response = upload(client, run_id)

    assert response.status_code == 409 and response.json()["detail"] == "run_finished"


# ---- the job -------------------------------------------------------------------------------------

def test_an_upload_returns_a_queued_job_that_finishes_with_banded_stage_results(make_app) -> None:
    worker = FakeWorker()
    client = make_app(worker)
    run_id = new_run(client)

    response = upload(client, run_id)

    assert response.status_code == 202
    first = response.json()
    assert first["status"] == "queued" and first["run_id"] == run_id
    assert first["expected_stages"] == ["B", "G"] and first["stages"] == []
    assert first["note"] == AUDIO_CHECK_NOTE
    done = wait_for(client, run_id, first["job_id"], "done")
    assert [s["stage"] for s in done["stages"]] == ["B", "G"]
    assert done["finished_at"] and done["error"] == ""
    hint = done["stages"][0]["hints"][0]
    assert hint["band"] == "medium"  # 30 hashes in a 200 s upload: the limit is 23
    assert hint["reference"]["title"] == "Drunk" and hint["offset_s"] == -5
    assert done["stages"][1]["similarity"]["hits"][0]["band"] == "high"  # recomputed, not "low"
    assert len(worker.received) == 1 and worker.received[0][:4] == b"RIFF"  # the upload itself


def test_the_job_belongs_to_its_run(make_app) -> None:
    client = make_app()
    one, two = new_run(client), new_run(client)
    job_id = upload(client, one).json()["job_id"]

    assert client.get(f"/runs/{two}/audio-jobs/{job_id}").status_code == 404
    assert client.get(f"/runs/{one}/audio-jobs/nope").status_code == 404


def test_the_run_view_carries_the_latest_job_with_bands(make_app) -> None:
    client = make_app()
    run_id = new_run(client)
    assert client.get(f"/runs/{run_id}").json()["audio_check"] is None
    job_id = upload(client, run_id).json()["job_id"]
    wait_for(client, run_id, job_id, "done")

    view = client.get(f"/runs/{run_id}").json()

    assert view["audio_check"]["job_id"] == job_id and view["audio_check"]["status"] == "done"
    assert view["audio_check"]["stages"][0]["hints"][0]["band"] == "medium"


def test_one_check_per_run_unless_it_failed(make_app) -> None:
    client = make_app(FakeWorker(error=RuntimeError("secret detail")))
    run_id = new_run(client)
    job_id = upload(client, run_id).json()["job_id"]
    failed = wait_for(client, run_id, job_id, "failed")

    assert failed["error"] == "The audio check failed." and "secret" not in str(failed)
    assert [s["stage"] for s in failed["stages"]] == ["B"]  # what finished before it broke stays
    again = upload(client, run_id)  # a failed job can be followed by another

    assert again.status_code == 202 and again.json()["job_id"] != job_id

    ok = make_app()
    other = new_run(ok)
    wait_for(ok, other, upload(ok, other).json()["job_id"], "done")
    second = upload(ok, other)
    assert second.status_code == 409 and second.json()["detail"] == "audio_already_analysed"


def test_a_second_upload_while_the_first_runs_is_409(make_app) -> None:
    gate = threading.Event()
    client = make_app(FakeWorker(gate))
    run_id = new_run(client)
    job_id = upload(client, run_id).json()["job_id"]

    response = upload(client, run_id)

    assert response.status_code == 409 and response.json()["detail"] == "audio_already_analysed"
    gate.set()
    wait_for(client, run_id, job_id, "done")


def test_jobs_wait_their_turn_and_a_full_queue_is_503_with_retry_after(make_app) -> None:
    gate = threading.Event()
    client = make_app(FakeWorker(gate))
    runs = [new_run(client) for _ in range(AUDIO_JOB_QUEUE + 2)]
    jobs = [upload(client, r).json()["job_id"] for r in runs[: AUDIO_JOB_QUEUE + 1]]
    wait_for(client, runs[0], jobs[0], "running")

    assert [job_of(client, r, j)["status"] for r, j in zip(runs, jobs, strict=False)] == [
        "running", *["queued"] * AUDIO_JOB_QUEUE]
    refused = upload(client, runs[-1])
    assert refused.status_code == 503 and refused.json()["code"] == "audio_busy"
    assert int(refused.headers["Retry-After"]) > 0
    gate.set()
    for r, j in zip(runs, jobs, strict=False):
        wait_for(client, r, j, "done")
    assert upload(client, runs[-1]).status_code == 202  # the queue has room again


# ---- what is refused, and what is kept -----------------------------------------------------------

def test_bad_uploads_are_refused_before_a_job_exists(make_app) -> None:
    client = make_app(audio_max_bytes=250_000)
    run_id = new_run(client)

    for data, status, code in (
        (b"this is not audio" * 50, 415, "unsupported_format"),
        (wav(seconds=2), 422, "too_short"),
        (wav(seconds=30), 413, "too_large"),
    ):
        response = upload(client, run_id, data)
        assert (response.status_code, response.json()["code"]) == (status, code)
    assert client.get(f"/runs/{run_id}").json()["audio_check"] is None
    assert upload(client, run_id, wav(seconds=12)).status_code == 202  # the slot was released


def test_a_missing_file_field_is_unreadable(make_app) -> None:
    client = make_app()
    response = client.post(f"/runs/{new_run(client)}/audio-jobs", data={"other": "x"})

    assert response.status_code == 422


def test_the_audio_itself_is_never_stored(make_app, tmp_path) -> None:
    client = make_app()
    run_id = new_run(client)
    data = wav()
    wait_for(client, run_id, upload(client, run_id, data).json()["job_id"], "done")

    stored = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())

    assert data[2000:2064] not in stored  # noise: it appears nowhere on disk
    assert b"audio_jobs" in stored  # the results are


def test_missing_audio_extra_is_503_audio_unavailable(make_app, monkeypatch) -> None:
    client = make_app()
    from music_rights_agent.audio import validation

    def missing(*args, **kwargs):
        raise ModuleNotFoundError("soundfile")

    monkeypatch.setattr(validation, "validate_upload", missing)
    response = upload(client, new_run(client))

    assert response.status_code == 503 and response.json()["code"] == "audio_unavailable"
