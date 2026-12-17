"""Stage F in the job API: the detector arrives owner-only with its measured error rates."""

import pytest
from audio_job_helpers import Apps, WithDetector, new_run, upload, wait_for

pytest.importorskip("soundfile")


@pytest.fixture
def make_app(tmp_path, calls):  # `calls`: the API conftest's fake checks (no LLM)
    apps = Apps(tmp_path)
    yield apps.build
    apps.close()


def test_the_detector_stage_arrives_owner_only_with_its_error_rates(make_app) -> None:
    client = make_app(WithDetector())
    run_id = new_run(client)

    first = upload(client, run_id).json()
    done = wait_for(client, run_id, first["job_id"], "done")

    assert first["expected_stages"] == ["B", "F", "G"]
    assert [s["stage"] for s in done["stages"]] == ["B", "F", "G"]
    detector = done["stages"][1]
    assert detector["owner_only"] is True and detector["flagged"] is True
    assert detector["rates"]["human_tracks"] == 688 and detector["rates"]["human_flagged"] == 2
    assert (detector["window_start_s"], detector["window_end_s"]) == (0, 120)
    assert "band" not in detector  # the detector has a flag and error rates, not a band
    view = client.get(f"/runs/{run_id}").json()["audio_check"]
    assert view["stages"][1]["stage"] == "F"  # the access code is the owner until login exists
