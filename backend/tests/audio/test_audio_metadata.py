"""AUDIO_MODE=light: format, duration and tags read with mutagen (core install, no soundfile)."""

import pytest
from audio_file_helpers import make_flac, make_mp3, make_wav

from music_rights_agent.audio.errors import AudioValidationError
from music_rights_agent.audio.metadata import MAX_TAG_CHARS, read_audio_info

MAX = 20 * 1024 * 1024


def code_of(data: bytes, max_bytes: int = MAX) -> str:
    with pytest.raises(AudioValidationError) as error:
        read_audio_info(data, max_bytes)
    return error.value.code


def test_a_wav_gives_format_duration_rate_channels_and_size() -> None:
    data = make_wav(seconds=3, rate=8000)

    info = read_audio_info(data, MAX)

    assert (info.format, info.duration_s, info.sample_rate, info.channels) == ("WAV", 3.0, 8000, 1)
    assert info.size_bytes == len(data) and info.bitrate_kbps == 128
    assert info.tags.model_dump() == {"title": None, "artist": None, "album": None}


def test_an_mp3_gives_its_bitrate_and_id3_tags() -> None:
    info = read_audio_info(make_mp3(title="Neon", artist="Sori", album="Night"), MAX)

    assert (info.format, info.sample_rate, info.channels, info.bitrate_kbps) == (
        "MP3", 44100, 2, 128,
    )
    assert info.tags.model_dump() == {"title": "Neon", "artist": "Sori", "album": "Night"}


def test_a_flac_gives_its_duration_and_vorbis_comments() -> None:
    info = read_audio_info(make_flac(seconds=5, title="Neon", artist="Sori"), MAX)

    assert (info.format, info.duration_s, info.sample_rate) == ("FLAC", 5.0, 44100)
    assert info.tags.title == "Neon" and info.tags.artist == "Sori" and info.tags.album is None


def test_a_wav_with_id3_tags_shows_them() -> None:
    info = read_audio_info(make_wav(title="Song", album="LP"), MAX)

    assert (info.tags.title, info.tags.artist, info.tags.album) == ("Song", None, "LP")


def test_the_result_says_that_similarity_needs_full_mode() -> None:
    assert read_audio_info(make_wav(), MAX).note == "Similarity check needs full mode."


def test_tags_lose_control_characters_and_are_cut_to_a_limit() -> None:
    data = make_wav(title="A\x00B\x1b[31m", artist="x" * 1000, album="\x01\x02")

    info = read_audio_info(data, MAX)

    assert info.tags.title == "A B [31m"
    assert info.tags.artist == "x" * MAX_TAG_CHARS
    assert info.tags.album is None  # nothing but control characters is no tag


@pytest.mark.parametrize(
    "data",
    [b"just some text" * 100, b"\x89PNG\r\n\x1a\n" + bytes(600), b"OggS" + bytes(600)],
    ids=["text", "png", "ogg"],
)
def test_other_types_are_unsupported_whatever_the_name_says(data) -> None:
    assert code_of(data) == "unsupported_format"


@pytest.mark.parametrize(
    "data",
    [make_wav()[:30], make_mp3()[:100], make_flac()[:20]],
    ids=["wav", "mp3", "flac"],
)
def test_a_cut_off_file_is_unreadable(data) -> None:
    assert code_of(data) == "unreadable"


def test_an_empty_file_is_unreadable() -> None:
    assert code_of(b"") == "unreadable"


def test_a_file_over_the_limit_is_too_large_before_anything_is_read() -> None:
    data = make_wav()

    assert code_of(data, max_bytes=len(data) - 1) == "too_large"
    assert read_audio_info(data, max_bytes=len(data)).size_bytes == len(data)
