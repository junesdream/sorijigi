"""Altered copies of evals/audio_transforms.py. Needs soundfile and scipy (audio extra)."""

import io
import sys
from pathlib import Path

import numpy as np
import pytest

sf = pytest.importorskip("soundfile")
pytest.importorskip("scipy")

sys.path.insert(0, str(Path(__file__).parents[2] / "evals"))

import audio_transforms as tf  # noqa: E402

RATE = 16_000


def song(seconds: float = 60.0) -> np.ndarray:
    rng = np.random.default_rng(0)
    t = np.arange(int(seconds * RATE)) / RATE
    tone = 0.2 * np.sin(2 * np.pi * 440 * t) + 0.1 * np.sin(2 * np.pi * 1500 * t)
    return (tone + 0.02 * rng.normal(size=len(t))).astype(np.float32)


def info(data: bytes):
    return sf.info(io.BytesIO(data))


def test_speed_changes_the_length_by_five_percent() -> None:
    wave = song(20)

    assert len(tf.speed(wave, 1.05)) == pytest.approx(len(wave) / 1.05, abs=2)
    assert len(tf.speed(wave, 0.95)) == pytest.approx(len(wave) / 0.95, abs=2)


def test_noise_has_the_requested_snr_and_is_reproducible() -> None:
    wave = song(20)

    a = tf.add_noise(wave, 20.0, np.random.default_rng(3))
    b = tf.add_noise(wave, 20.0, np.random.default_rng(3))

    assert tf.snr_db(wave, a) == pytest.approx(20.0, abs=0.2)
    assert np.array_equal(a, b)


def test_equalize_cuts_low_and_high_frequencies_but_keeps_the_middle() -> None:
    t = np.arange(RATE * 2) / RATE
    low, mid, high = (np.sin(2 * np.pi * f * t).astype(np.float32) for f in (40, 1000, 7500))

    def level(x: np.ndarray) -> float:
        return float(np.sqrt(np.mean(tf.equalize(x, RATE, 200, 4000)[RATE // 2 :] ** 2)))

    assert level(low) < 0.1 and level(high) < 0.3 and level(mid) > 0.6  # 0.7 = unchanged sine


def test_excerpt_is_30_seconds_from_a_later_part_and_none_for_short_songs() -> None:
    wave, rng = song(120), np.random.default_rng(0)

    part, offset = tf.excerpt(wave, RATE, 30.0, rng)

    assert len(part) == 30 * RATE and 0 < offset <= 90
    assert tf.excerpt(song(35), RATE, 30.0, rng) is None


def test_make_copies_gives_five_valid_audio_files_and_is_deterministic() -> None:
    wave = song(60)

    copies = tf.make_copies(wave, RATE, index=0, seed=0)
    again = tf.make_copies(wave, RATE, index=0, seed=0)

    assert [c.transform for c in copies] == list(tf.TRANSFORMS)
    assert [c.data for c in copies] == [c.data for c in again]
    formats = {c.transform: info(c.data).format for c in copies}
    assert formats["mp3"] == "MP3" and formats["eq"] == "WAV"
    assert info(copies[3].data).duration == pytest.approx(30.0, abs=0.1)  # excerpt
    assert info(copies[4].data).samplerate == 44_100


def test_speed_direction_alternates_with_the_reference_index() -> None:
    wave = song(40)

    even = {c.transform: c for c in tf.make_copies(wave, RATE, index=0)}["speed"]
    odd = {c.transform: c for c in tf.make_copies(wave, RATE, index=1)}["speed"]

    assert info(even.data).duration < 40 < info(odd.data).duration


def test_a_short_song_has_no_excerpt_copy() -> None:
    copies = tf.make_copies(song(30), RATE, index=0)

    assert "excerpt" not in [c.transform for c in copies]
