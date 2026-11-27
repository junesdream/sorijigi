"""The shared embedding pipeline. Signal-path tests need soundfile and scipy (the `audio` extra);
the model test also needs torch and downloads/uses the pinned model. Skipped without the extra."""

import numpy as np
import pytest

pytest.importorskip("soundfile")
pytest.importorskip("scipy")

import soundfile as sf  # noqa: E402

from music_rights_agent.audio import embed  # noqa: E402
from music_rights_agent.audio.constants import EMBEDDING_DIM, MODEL_RATE  # noqa: E402


def tone(seconds: float, rate: int, freq: float = 440.0) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_any_sample_rate_ends_at_48_khz_through_16_khz() -> None:
    for rate in (16_000, 22_050, 44_100, 48_000):
        out = embed.to_model_rate(tone(2, rate), rate)
        assert abs(len(out) - 2 * MODEL_RATE) <= 2


def test_windows_are_ten_seconds_and_a_short_tail_is_dropped() -> None:
    size = 10 * MODEL_RATE

    lengths = [len(w) for w in embed.split_windows(np.zeros(25 * MODEL_RATE))]

    assert lengths == [size, size, 5 * MODEL_RATE]
    assert len(embed.split_windows(np.zeros(23 * MODEL_RATE))) == 2  # 3 s tail dropped
    assert len(embed.split_windows(np.zeros(4 * MODEL_RATE))) == 1  # never empty


def test_long_songs_use_at_most_max_windows_spread_over_the_track() -> None:
    wave = np.arange(600 * MODEL_RATE, dtype=np.float32)

    windows = embed.split_windows(wave)

    assert len(windows) == 12
    assert windows[0][0] == 0 and windows[-1][0] >= 540 * MODEL_RATE  # reaches the end


def test_decode_mono_averages_the_channels(tmp_path) -> None:
    stereo = np.stack([tone(1, 16_000), -tone(1, 16_000)], axis=1)
    sf.write(tmp_path / "x.wav", stereo, 16_000)

    wave, rate = embed.decode_mono(str(tmp_path / "x.wav"))

    assert rate == 16_000 and wave.ndim == 1 and np.allclose(wave, 0, atol=1e-3)


def test_too_short_audio_is_rejected_before_the_model_is_loaded() -> None:
    with pytest.raises(ValueError, match="shorter"):
        embed.embed_waveform(tone(1, 16_000), 16_000)


def test_embedding_is_a_deterministic_unit_vector_same_for_file_and_waveform(tmp_path) -> None:
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    noise = np.random.default_rng(0).normal(size=12 * 44_100).astype(np.float32)
    wave = tone(12, 44_100) + 0.05 * noise
    sf.write(tmp_path / "t.wav", wave, 44_100, subtype="FLOAT")

    first = embed.embed_waveform(wave, 44_100)
    again = embed.embed_file(str(tmp_path / "t.wav"))

    assert first.shape == (EMBEDDING_DIM,) and np.linalg.norm(first) == pytest.approx(1.0, abs=1e-4)
    assert float(first @ again) == pytest.approx(1.0, abs=1e-3)
