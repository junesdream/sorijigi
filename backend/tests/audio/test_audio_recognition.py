"""Stage A2 (AudD) against a fake transport: no request leaves the machine, none is paid."""

import io

import httpx
import numpy as np
import pytest
from pydantic import SecretStr, ValidationError

from music_rights_agent.audio import constants
from music_rights_agent.audio.recognition import (
    REFUSED,
    UNREACHABLE,
    UNREADABLE,
    AuddClient,
    excerpts,
    from_settings,
    parse_match,
)
from music_rights_agent.audio.stages import recognition_on
from music_rights_agent.audio.worker import LocalWorker
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import RecognitionStage

TOKEN = "audd-test-token-not-real"
RATE = 8000
MATCH = {"artist": "Imagine Dragons", "title": "Warriors", "album": "Warriors",
         "release_date": "2014-09-18", "label": "Universal", "timecode": "00:40",
         "song_link": "https://lis.tn/Warriors"}


def on(**extra) -> Settings:
    return Settings(_env_file=None, audio_recognition="audd", audd_api_token=SecretStr(TOKEN),
                    **extra)


def tone(seconds: float) -> np.ndarray:
    return np.sin(np.arange(int(seconds * RATE)) * 0.05).astype(np.float32)


class Fake:
    """Answers each request with the next answer and records what it was sent."""

    def __init__(self, *answers: httpx.Response | Exception) -> None:
        self.answers, self.requests = list(answers), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append((request, request.read()))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok(result: object) -> httpx.Response:
    return httpx.Response(200, json={"status": "success", "result": result})


def error(code: int) -> httpx.Response:
    return httpx.Response(200, json={"status": "error",
                                     "error": {"error_code": code, "error_message": TOKEN}})


def ask(fake: Fake, count: int = 3):
    client = AuddClient(TOKEN, transport=httpx.MockTransport(fake))
    return client.identify((10.0 * i, 10.0 * i + 12, b"RIFF") for i in range(count))


# ---- excerpts -----------------------------------------------------------------------------------

def test_three_excerpts_of_12_s_inside_a_long_track() -> None:
    cut = excerpts(tone(100), RATE)
    assert [start for start, _ in cut] == [20.0, 50.0, 80.0]
    assert all(len(w) == 12 * RATE for _, w in cut)


def test_excerpts_do_not_overlap_or_run_past_the_end() -> None:
    cut = excerpts(tone(30), RATE)
    starts = [s for s, _ in cut]
    assert starts == [6.0, 18.0]  # 50 % (15 s) would overlap the first; 80 % is moved to 18 s
    assert all(s + 12 <= 30 for s in starts)


def test_a_short_track_is_sent_whole_and_a_very_short_one_not_at_all() -> None:
    assert [len(w) for _, w in excerpts(tone(8), RATE)] == [8 * RATE]
    assert excerpts(tone(constants.RECOGNITION_MIN_S - 1), RATE) == []


# ---- the client ---------------------------------------------------------------------------------

def test_a_match_is_kept_once_with_the_excerpt_it_came_from() -> None:
    fake = Fake(ok(None), ok(MATCH), ok(dict(MATCH, title="warriors")))
    result = ask(fake)
    assert result.status == "done" and result.sent == 3
    [hit] = result.recordings
    assert (hit.title, hit.artist, hit.timecode) == ("Warriors", "Imagine Dragons", "00:40")
    assert (hit.excerpt_start_s, hit.excerpt_end_s) == (10.0, 22.0)
    assert hit.url == "https://lis.tn/Warriors"


def test_the_token_goes_in_the_body_over_https_and_never_in_the_url() -> None:
    fake = Fake(ok(None))
    ask(fake, 1)
    [(request, body)] = fake.requests
    assert request.url.scheme == "https" and TOKEN not in str(request.url)
    assert TOKEN.encode() in body and b'filename="excerpt.wav"' in body


def test_no_match_is_done_with_nothing_found() -> None:
    result = ask(Fake(ok(None), ok([]), ok({})))
    assert (result.status, result.recordings, result.sent) == ("done", [], 3)


@pytest.mark.parametrize("code", [900, 901])
def test_an_account_error_stops_at_once_without_echoing_the_message(code) -> None:
    result = ask(Fake(error(code)))
    assert (result.status, result.reason, result.sent) == ("unavailable", REFUSED, 1)
    assert TOKEN not in result.model_dump_json()


def test_an_excerpt_the_service_cannot_read_is_skipped() -> None:
    assert ask(Fake(error(300), ok(MATCH))).recordings[0].title == "Warriors"
    none_read = ask(Fake(error(300)))
    assert (none_read.status, none_read.reason) == ("unavailable", UNREADABLE)


@pytest.mark.parametrize("answer", [
    httpx.ConnectError(TOKEN), httpx.Response(502), httpx.Response(200, text="<html>"),
])
def test_a_service_that_cannot_be_reached_says_so_without_details(answer) -> None:
    result = ask(Fake(answer))
    assert (result.status, result.reason) == ("unavailable", UNREACHABLE)
    assert TOKEN not in result.model_dump_json()


def test_parse_match_needs_title_and_artist_and_drops_unsafe_links() -> None:
    assert parse_match({"title": "T"}, 0, 12) is None
    hit = parse_match([dict(MATCH, song_link="javascript:alert(1)")], 0, 12)
    assert hit is not None and hit.url is None


# ---- switches and the stage ---------------------------------------------------------------------

def test_off_by_default_and_without_a_token() -> None:
    assert from_settings(Settings(_env_file=None)) is None
    no_token = Settings(_env_file=None, audio_recognition="audd")
    assert from_settings(no_token) is None and not recognition_on(no_token)
    assert recognition_on(on())


def test_the_worker_runs_a2_only_when_it_is_on() -> None:
    functions = {"A2": lambda data, s: None, "B": lambda data, s: None}
    assert LocalWorker(Settings(_env_file=None), functions=functions).stages == ["B"]
    assert LocalWorker(on(), functions=functions).stages == ["A2", "B"]


def test_the_stage_sends_wav_excerpts_and_reports_what_it_found() -> None:
    sf = pytest.importorskip("soundfile")
    pytest.importorskip("scipy")
    from music_rights_agent.audio.stage_recognition import recognition_stage

    buffer = io.BytesIO()
    sf.write(buffer, tone(60), RATE, format="WAV")
    fake = Fake(ok(None), ok(MATCH), ok(None))
    stage = recognition_stage(buffer.getvalue(), on(), httpx.MockTransport(fake))
    assert stage.status == "done" and stage.excerpts == 3
    assert stage.recordings[0].excerpt_start_s == 30.0
    assert all(body.count(b"RIFF") == 1 for _, body in fake.requests)


def test_the_stage_is_unavailable_when_off() -> None:
    pytest.importorskip("soundfile")
    pytest.importorskip("scipy")
    from music_rights_agent.audio.stage_recognition import recognition_stage

    stage = recognition_stage(b"", Settings(_env_file=None))
    assert stage.status == "unavailable" and "AUDIO_RECOGNITION" in stage.reason


def test_a_stage_that_is_not_done_has_no_recordings() -> None:
    hit = parse_match(MATCH, 0, 12)
    with pytest.raises(ValidationError):
        RecognitionStage(status="unavailable", reason="off", recordings=[hit])
