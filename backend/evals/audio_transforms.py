"""Altered copies of a reference song for evals/audio_eval.py: what a copier might do to a track.

Pure signal code (numpy, scipy, soundfile), no model. Every random choice comes from a generator
seeded with (seed, reference index), so the same references give the same copies. Each copy is
returned as the bytes of an audio file, because the evaluation sends them through the same
validation and similarity path as an upload.
"""

import io
import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

TRANSFORMS = ("speed", "eq", "noise", "excerpt", "mp3")
SPEED_STEP = 0.05  # +5 % for even reference indexes, -5 % for odd ones (balanced, no randomness)
NOISE_SNR_DB = 20.0
EXCERPT_S = 30.0
MIN_EXCERPT_SOURCE_S = 40.0  # a 30 s excerpt of a 35 s song would be the whole song
MP3_RATE = 44_100  # a typical upload; the reference audio is 16 kHz mono
MP3_LEVEL = 0.65  # libsndfile compression level that gives about 128 kbps for mono


@dataclass(frozen=True)
class Copy:
    transform: str
    data: bytes
    detail: str  # the parameters that were drawn, for the CSV


def speed(wave: np.ndarray, factor: float) -> np.ndarray:
    """Play the song `factor` times faster (tempo and pitch change together, like a resample)."""
    ratio = Fraction(100, round(100 * factor))  # 1.05 -> 20/21
    return resample_poly(wave, ratio.numerator, ratio.denominator).astype(np.float32)


def equalize(wave: np.ndarray, rate: int, low_hz: float, high_hz: float) -> np.ndarray:
    """Band-pass EQ: cut the bass below `low_hz` and the treble above `high_hz` (2nd order)."""
    sos = butter(2, [low_hz, high_hz], btype="bandpass", fs=rate, output="sos")
    return sosfilt(sos, wave).astype(np.float32)


def snr_db(clean: np.ndarray, noisy: np.ndarray) -> float:
    noise = noisy - clean
    return 10 * math.log10(float(np.mean(clean**2)) / float(np.mean(noise**2)))


def add_noise(wave: np.ndarray, snr: float, rng: np.random.Generator) -> np.ndarray:
    """White noise so that signal power / noise power = `snr` dB."""
    noise_power = float(np.mean(wave**2)) / 10 ** (snr / 10)
    noise = rng.normal(0.0, math.sqrt(noise_power), len(wave))
    return (wave + noise).astype(np.float32)


def excerpt(
    wave: np.ndarray, rate: int, seconds: float, rng: np.random.Generator
) -> tuple[np.ndarray, float] | None:
    """`seconds` of the song from a random offset (not the opening); None if the song is short."""
    spare = len(wave) / rate - seconds
    if spare < MIN_EXCERPT_SOURCE_S - seconds:
        return None
    offset = float(rng.uniform(0.1 * spare, spare))  # not the opening: a different part
    start = int(offset * rate)
    return wave[start : start + int(seconds * rate)], offset


def _protect(wave: np.ndarray) -> np.ndarray:
    """Scale down only if the copy would clip when written as 16-bit PCM."""
    peak = float(np.max(np.abs(wave))) if len(wave) else 0.0
    return wave * (0.99 / peak) if peak > 0.99 else wave


def to_wav(wave: np.ndarray, rate: int) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, _protect(wave), rate, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def to_mp3(wave: np.ndarray, rate: int) -> bytes:
    """Re-encode as a typical upload: 44.1 kHz MP3, 128 kbps constant (libsndfile's LAME)."""
    up = resample_poly(wave, MP3_RATE // math.gcd(MP3_RATE, rate), rate // math.gcd(MP3_RATE, rate))
    buffer = io.BytesIO()
    sf.write(buffer, _protect(up.astype(np.float32)), MP3_RATE, format="MP3",
             bitrate_mode="CONSTANT", compression_level=MP3_LEVEL)
    return buffer.getvalue()


def make_copies(wave: np.ndarray, rate: int, index: int, seed: int = 0) -> list[Copy]:
    """The altered copies of one reference. `index` is its position among the references."""
    rng = np.random.default_rng([seed, index])
    factor = 1 + SPEED_STEP if index % 2 == 0 else 1 - SPEED_STEP
    low, high = float(rng.uniform(150, 300)), float(rng.uniform(3500, 5500))
    copies = [
        Copy("speed", to_wav(speed(wave, factor), rate), f"x{factor:.2f}"),
        Copy("eq", to_wav(equalize(wave, rate, low, high), rate), f"{low:.0f}-{high:.0f} Hz"),
        Copy("noise", to_wav(add_noise(wave, NOISE_SNR_DB, rng), rate), f"{NOISE_SNR_DB:g} dB SNR"),
    ]
    part = excerpt(wave, rate, EXCERPT_S, rng)
    if part is not None:
        detail = f"{EXCERPT_S:g} s from {part[1]:.0f} s"
        copies.append(Copy("excerpt", to_wav(part[0], rate), detail))
    copies.append(Copy("mp3", to_mp3(wave, rate), f"{MP3_RATE} Hz, 128 kbps"))
    return copies
