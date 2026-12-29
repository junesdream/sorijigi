"""POST /runs/{id}/audio-info (AUDIO_MODE=light): real mutagen, no fake, no similarity."""

import pytest
from audio_file_helpers import make_flac, make_mp3, make_wav
from conftest import VALID
from pydantic import ValidationError

from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.runs import get_run, set_status

NOTE = "Similarity check needs full mode."


@pytest.fixture
def light(make_client):
    return make_client(audio_mode="light")


def new_run(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def upload(client, run_id: str, data: bytes | None = None, name: str = "track.wav"):
    data = make_wav() if data is None else data
    return client.post(
        f"/runs/{run_id}/audio-info", files={"file": (name, data, "audio/wav")}
    )


def test_the_mode_is_off_unless_it_is_set_and_must_be_a_known_one() -> None:
    assert Settings(_env_file=None).audio_mode == "off"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, audio_mode="maybe")


def test_health_reports_the_mode(make_client) -> None:
    modes = {m: make_client(audio_mode=m).get("/health").json() for m in ("off", "light", "full")}

    assert modes == {m: {"status": "ok", "audio_mode": m, "audio_excerpts_sent": False}
                     for m in ("off", "light", "full")}


def test_no_session_is_401(make_client) -> None:
    client = make_client(user=None, audio_mode="light")

    assert upload(client, "any").status_code == 401


@pytest.mark.parametrize("mode", ["off", "full"])
def test_the_route_is_404_audio_disabled_unless_the_mode_is_light(make_client, mode) -> None:
    client = make_client(audio_mode=mode)

    response = upload(client, new_run(client))

    assert response.status_code == 404 and response.json() == {"detail": "audio_disabled"}


def test_the_similarity_route_is_404_in_light_mode(light) -> None:
    response = light.post(
        f"/runs/{new_run(light)}/audio", files={"file": ("a.wav", make_wav(), "audio/wav")}
    )

    assert response.status_code == 404 and response.json() == {"detail": "audio_disabled"}


def test_unknown_run_is_404(light) -> None:
    response = upload(light, "nope")

    assert response.status_code == 404 and response.json()["detail"] == "unknown run"


def test_a_wav_returns_its_properties_and_the_run_view_has_them(light) -> None:
    run_id = new_run(light)

    response = upload(light, run_id, make_wav(seconds=3, title="Neon", artist="Sori"))

    assert response.status_code == 200
    body = response.json()
    assert body["format"] == "WAV" and body["duration_s"] == 3.0
    assert body["sample_rate"] == 8000 and body["channels"] == 1
    assert body["tags"] == {"title": "Neon", "artist": "Sori", "album": None}
    assert body["note"] == NOTE
    view = light.get(f"/runs/{run_id}").json()
    assert view["audio_file"] == body and view["audio"] is None  # stored, and no similarity


@pytest.mark.parametrize(
    ("data", "kind"),
    [(make_mp3(title="T"), "MP3"), (make_flac(title="T"), "FLAC")],
    ids=["mp3", "flac"],
)
def test_mp3_and_flac_are_read_too(light, data, kind) -> None:
    body = upload(light, new_run(light), data, name="track.bin").json()

    assert body["format"] == kind and body["tags"]["title"] == "T"


def test_a_run_without_an_audio_file_has_audio_file_null(light) -> None:
    assert light.get(f"/runs/{new_run(light)}").json()["audio_file"] is None


def test_the_stored_result_does_not_depend_on_the_wording_of_the_note(light) -> None:
    run_id = new_run(light)
    upload(light, run_id)

    stored = light.portal.call(get_run, light.app.state.db, run_id)["audio_info_json"]

    assert '"format":"WAV"' in stored and "note" not in stored


def test_a_second_upload_for_the_same_run_is_409(light) -> None:
    run_id = new_run(light)
    first = upload(light, run_id, make_wav(title="First")).json()

    response = upload(light, run_id, make_wav(title="Second"))

    assert response.status_code == 409 and response.json()["detail"] == "audio_already_analysed"
    assert light.get(f"/runs/{run_id}").json()["audio_file"] == first


@pytest.mark.parametrize("final", [RunStatus.DONE, RunStatus.ERROR])
def test_a_finished_run_is_409(light, final) -> None:
    run_id = new_run(light)
    light.portal.call(set_status, light.app.state.db, run_id, final)

    response = upload(light, run_id)

    assert response.status_code == 409 and response.json()["detail"] == "run_finished"


def test_a_text_file_named_wav_is_415_and_the_run_can_try_again(light) -> None:
    run_id = new_run(light)

    bad = upload(light, run_id, b"not audio at all" * 50, name="track.wav")

    assert bad.status_code == 415 and bad.json()["code"] == "unsupported_format"
    assert light.get(f"/runs/{run_id}").json()["audio_file"] is None  # nothing stored
    assert upload(light, run_id).status_code == 200


def test_a_cut_off_file_is_422_unreadable(light) -> None:
    response = upload(light, new_run(light), make_mp3()[:100])

    assert response.status_code == 422 and response.json()["code"] == "unreadable"


def test_a_request_without_a_file_field_is_422(light) -> None:
    response = light.post(
        f"/runs/{new_run(light)}/audio-info", files={"other": ("a.wav", b"x", "audio/wav")}
    )

    assert response.status_code == 422 and response.json()["code"] == "unreadable"


def test_a_declared_size_over_the_cap_is_413_without_reading_the_body(make_client) -> None:
    client = make_client(audio_mode="light", audio_max_bytes=1000)
    too_big = b"x" * (1000 + 1024 * 1024 + 1)  # more than the cap plus multipart overhead

    response = upload(client, new_run(client), too_big)

    assert response.status_code == 413 and response.json()["code"] == "too_large"


def test_a_file_over_the_cap_inside_the_body_limit_is_413(make_client) -> None:
    client = make_client(audio_mode="light", audio_max_bytes=1000)
    run_id = new_run(client)

    response = upload(client, run_id, make_wav())  # 32 KB: inside the body cap, over the file cap

    assert response.status_code == 413 and response.json()["code"] == "too_large"
    assert client.get(f"/runs/{run_id}").json()["audio_file"] is None


def test_the_upload_leaves_no_file_behind(light) -> None:
    def files() -> set[str]:  # app.db and its journal change all the time
        root = light.app.state.settings.data_dir
        return {str(p) for p in root.rglob("*") if p.is_file() and not p.name.startswith("app.db")}

    run_id = new_run(light)
    before = files()

    upload(light, run_id)

    assert files() == before


def test_light_mode_is_rate_limited_per_ip(make_client) -> None:
    client = make_client(audio_mode="light", rate_limit_audio="2/hour")
    run_id = new_run(client)

    codes = [upload(client, run_id).status_code for _ in range(3)]

    assert codes == [200, 409, 429]


def test_openapi_documents_the_route_and_its_result(light) -> None:
    operation = light.app.openapi()["paths"]["/runs/{run_id}/audio-info"]["post"]

    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/AudioFileInfo"
    }
    assert {"401", "404", "409", "413", "415", "422", "429"} <= set(operation["responses"])
