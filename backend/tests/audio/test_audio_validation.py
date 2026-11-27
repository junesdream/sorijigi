"""Upload validation: size, format from the header, duration. Needs soundfile (audio extra)."""

import io

import numpy as np
import pytest

sf = pytest.importorskip("soundfile")

from music_rights_agent.audio.validation import AudioValidationError, validate_upload  # noqa: E402
from music_rights_agent.config import Settings  # noqa: E402

RATE = 16_000
SETTINGS = Settings(_env_file=None)


def audio_bytes(seconds: float, fmt: str = "WAV", rate: int = RATE) -> bytes:
    t = np.arange(int(seconds * rate)) / rate
    wave = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    buffer = io.BytesIO()
    sf.write(buffer, wave, rate, format=fmt)
    return buffer.getvalue()


def code_of(data: bytes, settings: Settings = SETTINGS) -> str:
    with pytest.raises(AudioValidationError) as error:
        validate_upload(data, settings)
    return error.value.code


def test_a_valid_wav_is_accepted_and_described() -> None:
    info = validate_upload(audio_bytes(12), SETTINGS)

    assert info.format == "WAV" and info.sample_rate == RATE and info.channels == 1
    assert info.duration_s == pytest.approx(12, abs=0.1)
    assert info.size_bytes == len(audio_bytes(12))


def test_flac_is_accepted() -> None:
    assert validate_upload(audio_bytes(12, "FLAC"), SETTINGS).format == "FLAC"


def test_mp3_is_accepted_when_this_libsndfile_can_write_it() -> None:
    try:
        data = audio_bytes(12, "MP3", rate=44_100)
    except Exception:
        pytest.skip("this libsndfile cannot write MP3")

    assert validate_upload(data, SETTINGS).format == "MP3"


def test_text_bytes_are_an_unsupported_format() -> None:
    assert code_of(b"this is not audio at all, just text " * 100) == "unsupported_format"


def test_a_known_audio_format_outside_the_allow_list_is_unsupported() -> None:
    assert code_of(audio_bytes(12, "OGG")) == "unsupported_format"


def test_the_format_comes_from_the_header_not_from_a_name() -> None:
    # There is no file name in the API of validate_upload: only bytes are looked at.
    assert code_of(b"RIFF" + b"\x00" * 100) in {"unsupported_format", "unreadable"}


def test_a_file_over_the_size_limit_is_too_large_before_any_decoding() -> None:
    small = Settings(_env_file=None, audio_max_bytes=1000)

    assert code_of(b"\x00" * 1001, small) == "too_large"  # not even audio: size is checked first


def test_a_track_shorter_than_the_minimum_is_too_short() -> None:
    assert code_of(audio_bytes(5)) == "too_short"


def test_a_track_longer_than_the_maximum_is_too_long() -> None:
    short_limit = Settings(_env_file=None, audio_max_seconds=15)

    assert code_of(audio_bytes(20), short_limit) == "too_long"


def test_an_empty_upload_is_unreadable() -> None:
    assert code_of(b"") == "unreadable"


def test_an_error_has_a_message_and_a_stable_code() -> None:
    with pytest.raises(AudioValidationError) as error:
        validate_upload(audio_bytes(5), SETTINGS)

    assert error.value.code == "too_short" and "at least 10" in error.value.message
