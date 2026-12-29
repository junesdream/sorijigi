"""POST /runs/{id}/audio without the audio extra: the analysis is replaced by a fake."""

import json

import pytest
from conftest import VALID

from music_rights_agent.api import audio as audio_api
from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.schemas.audio import AUDIO_NOTE, AudioSimilarity, SimilarityHit
from music_rights_agent.schemas.run import RunStatus
from music_rights_agent.storage.runs import set_audio, set_status

HIT = SimilarityHit(
    title="Song", artist="Artist", license="CC-BY 4.0", url="http://freemusicarchive.org/x",
    score=0.5, band="medium",
)
RESULT = AudioSimilarity(
    hits=[HIT], model="laion/clap-htsat-unfused", reference_count=28, top_band="medium",
    note=AUDIO_NOTE,
)


class Analysis:
    """Stands in for audio_api._analyse and records what it was given."""

    def __init__(self) -> None:
        self.calls: list[int] = []
        self.error: AudioValidationError | None = None

    def __call__(self, data: bytes) -> AudioSimilarity:
        self.calls.append(len(data))
        if self.error:
            raise self.error
        return RESULT


@pytest.fixture
def analysis(monkeypatch) -> Analysis:
    fake = Analysis()
    monkeypatch.setattr(audio_api, "_analyse", fake)
    return fake


@pytest.fixture
def on(make_client):
    """A client with the full audio mode (similarity) switched on."""
    return make_client(audio_mode="full")


def new_run(client) -> str:
    return client.post("/runs", json=VALID).json()["run_id"]


def upload(client, run_id: str, data: bytes = b"audio" * 100, **kwargs):
    return client.post(
        f"/runs/{run_id}/audio", files={"file": ("track.wav", data, "audio/wav")}, **kwargs
    )


def test_no_session_is_401(make_client, analysis) -> None:
    client = make_client(user=None, audio_mode="full")

    assert upload(client, "any").status_code == 401
    assert analysis.calls == []


def test_audio_disabled_is_404_with_the_detail_audio_disabled(client, analysis) -> None:
    response = upload(client, new_run(client))

    assert response.status_code == 404 and response.json() == {"detail": "audio_disabled"}
    assert analysis.calls == []


def test_unknown_run_is_404(on, analysis) -> None:
    response = upload(on, "nope")

    assert response.status_code == 404 and response.json()["detail"] == "unknown run"


def test_upload_returns_the_similarity_and_the_run_view_has_it(on, analysis) -> None:
    run_id = new_run(on)

    response = upload(on, run_id)

    assert response.status_code == 200
    body = response.json()
    assert body["hits"][0] == {
        "title": "Song", "artist": "Artist", "license": "CC-BY 4.0",
        "url": "http://freemusicarchive.org/x", "score": 0.5, "band": "medium",
    }
    assert body["top_band"] == "medium"
    assert body["reference_count"] == 28 and body["note"] == AUDIO_NOTE
    assert on.get(f"/runs/{run_id}").json()["audio"] == body  # stored with the run
    assert analysis.calls == [500]


def test_the_bands_use_the_limits_of_the_app_not_those_of_the_analysis(
    make_client, analysis
) -> None:
    client = make_client(audio_mode="full", audio_band_high=0.4, audio_band_low=0.1)
    run_id = new_run(client)

    body = upload(client, run_id).json()  # the fake analysis says "medium" for 0.5

    assert body["hits"][0]["band"] == "high" and body["top_band"] == "high"
    assert client.get(f"/runs/{run_id}").json()["audio"] == body


def test_an_old_stored_result_without_bands_gets_them_in_the_run_view(on) -> None:
    run_id = new_run(on)
    old = {"hits": [{"title": "Song", "artist": "Artist", "license": "CC-BY 4.0",
                     "url": "http://freemusicarchive.org/x", "score": 0.93}],
           "model": "laion/clap-htsat-unfused", "reference_count": 28, "note": AUDIO_NOTE}
    on.portal.call(set_audio, on.app.state.db, run_id, json.dumps(old))  # as stored before P7.5b

    audio = on.get(f"/runs/{run_id}").json()["audio"]

    assert audio["hits"][0]["band"] == "high" and audio["top_band"] == "high"


def test_a_run_without_audio_has_audio_null(on) -> None:
    assert on.get(f"/runs/{new_run(on)}").json()["audio"] is None


def test_a_second_upload_for_the_same_run_is_409(on, analysis) -> None:
    run_id = new_run(on)
    upload(on, run_id)

    response = upload(on, run_id)

    assert response.status_code == 409 and response.json()["detail"] == "audio_already_analysed"
    assert analysis.calls == [500]  # not analysed again


@pytest.mark.parametrize("final", [RunStatus.DONE, RunStatus.ERROR])
def test_a_finished_run_is_409(on, analysis, final) -> None:
    run_id = new_run(on)
    on.portal.call(set_status, on.app.state.db, run_id, final)

    response = upload(on, run_id)

    assert response.status_code == 409 and response.json()["detail"] == "run_finished"
    assert analysis.calls == []


@pytest.mark.parametrize(
    ("code", "http_status"),
    [("too_large", 413), ("unsupported_format", 415), ("too_short", 422),
     ("too_long", 422), ("unreadable", 422)],
)
def test_validation_errors_map_to_status_codes_with_the_code_in_the_body(
    on, analysis, code, http_status
) -> None:
    analysis.error = AudioValidationError(code, "explained")
    run_id = new_run(on)

    response = upload(on, run_id)

    assert response.status_code == http_status
    assert response.json() == {"detail": "explained", "code": code}
    assert on.get(f"/runs/{run_id}").json()["audio"] is None  # nothing stored
    assert upload(on, run_id).status_code == http_status  # and the run can try again


def test_a_busy_analysis_fails_fast_with_503_audio_busy_and_retry_after(on, analysis) -> None:
    run_id = new_run(on)
    lock = on.app.state.audio_lock
    on.portal.call(lock.acquire)  # another analysis is running

    busy = upload(on, run_id)
    on.portal.call(lambda: lock.release())
    again = upload(on, run_id)

    assert busy.status_code == 503 and busy.json()["code"] == "audio_busy"
    assert int(busy.headers["retry-after"]) > 0
    assert analysis.calls == [500]  # only the second request was analysed: nothing was queued
    assert again.status_code == 200  # the run itself was not used up by the busy answer


def test_a_declared_size_over_the_cap_is_rejected_without_reading_the_body(
    make_client, analysis
) -> None:
    client = make_client(audio_mode="full", audio_max_bytes=1000)
    run_id = new_run(client)
    too_big = b"x" * (1000 + 1024 * 1024 + 1)  # more than the cap plus multipart overhead

    response = upload(client, run_id, too_big)

    assert response.status_code == 413 and response.json()["code"] == "too_large"
    assert analysis.calls == []


def test_a_body_without_content_length_is_capped_while_reading(make_client, analysis) -> None:
    client = make_client(audio_mode="full", audio_max_bytes=1000)
    run_id = new_run(client)
    boundary = "xxboundaryxx"
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            'filename="a.wav"\r\n\r\n').encode()

    def chunks():  # chunked transfer: no Content-Length header
        yield head
        for _ in range(3):
            yield b"x" * (600 * 1024)  # over the cap after the second chunk

    response = client.post(
        f"/runs/{run_id}/audio", content=chunks(),
        headers={"content-type": f"multipart/form-data; boundary={boundary}"},
    )

    assert response.status_code == 413 and analysis.calls == []


def test_at_most_max_bytes_plus_one_of_the_file_is_read(make_client, analysis) -> None:
    client = make_client(audio_mode="full", audio_max_bytes=1000)
    run_id = new_run(client)

    upload(client, run_id, b"x" * 1500)  # inside the body cap, over the file cap

    assert analysis.calls == [1001]  # the analysis (validation) sees "larger than the limit"


def test_a_request_without_a_file_field_is_422(on, analysis) -> None:
    response = on.post(f"/runs/{new_run(on)}/audio", files={"other": ("a.wav", b"x", "audio/wav")})

    assert response.status_code == 422 and response.json()["code"] == "unreadable"
    assert analysis.calls == []


def test_audio_is_rate_limited_per_ip(make_client, analysis) -> None:
    client = make_client(audio_mode="full", rate_limit_audio="2/hour")
    run_id = new_run(client)

    codes = [upload(client, run_id).status_code for _ in range(3)]

    assert codes == [200, 409, 429]


def test_the_similarity_route_is_404_in_light_mode(make_client, analysis) -> None:
    client = make_client(audio_mode="light")

    response = upload(client, new_run(client))

    assert response.status_code == 404 and response.json() == {"detail": "audio_disabled"}
    assert analysis.calls == []


def test_health_shows_the_audio_mode(client, on) -> None:
    off_only = {"status": "ok", "audio_mode": "off", "audio_excerpts_sent": False}
    assert client.get("/health").json() == off_only
    assert on.get("/health").json() == {**off_only, "audio_mode": "full"}
