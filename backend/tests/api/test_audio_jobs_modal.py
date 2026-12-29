"""The job API with a ModalWorker in place of the local worker: the backend, the storage, the
bands and the routes do not change. The Modal Server is the real server app around a fake worker,
reached through an ASGI transport."""

import httpx
import pytest
from audio_job_helpers import Apps, FakeWorker, new_run, upload, wait_for

pytest.importorskip("soundfile")

from music_rights_agent.audio.modal_worker import ModalWorker  # noqa: E402
from music_rights_agent.audio.remote_server import create_remote_app  # noqa: E402

URL = "https://workspace--sorijigi-audio-server.modal.run"


@pytest.fixture
def make_app(tmp_path, calls):  # `calls`: the API conftest's fake checks (no LLM)
    apps = Apps(tmp_path)
    yield apps.build
    apps.close()


def modal_worker(remote: FakeWorker) -> ModalWorker:
    app = create_remote_app(remote, max_bytes=1_000_000)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL)
    return ModalWorker(URL, "wk-a.ws-b", ["B", "G"], client=client)


def test_a_job_runs_on_the_modal_worker_and_stores_its_results(make_app) -> None:
    remote = FakeWorker()
    client = make_app(worker=modal_worker(remote))
    run_id = new_run(client)

    response = upload(client, run_id)
    assert response.status_code == 202
    assert response.json()["expected_stages"] == ["B", "G"]
    job = wait_for(client, run_id, response.json()["job_id"], "done")

    assert [s["stage"] for s in job["stages"]] == ["B", "G"]
    assert job["stages"][0]["hints"][0]["band"] == "medium"  # added by the backend on read
    assert job["stages"][1]["similarity"]["hits"][0]["band"] == "high"  # recomputed, not "low"
    assert len(remote.received) == 1  # the Server got the upload once
    assert client.get(f"/runs/{run_id}").json()["audio_check"]["status"] == "done"
