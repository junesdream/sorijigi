"""The transforms of the audio eval set, by the names frozen in audio_set_schema.py.

`apply(name, wave, rate, rng, partner)` returns what a copier might make of a reference: a
re-encode, an altered copy, the reference under another track, or 10 s of it inside another
track. Every result carries the ground truth of where its stretches come from (`segments`), which
is what a landmark stage is judged on. Pure signal code; pitch and tempo changes use librosa
(extra `audio-synth`), imported only when such a transform runs. Deterministic for a given rng.
"""

import io
import math
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np
import soundfile as sf
from audio_set_schema import ALTERED_COPIES, EXACT_COPIES, MIXES, PACK_LIKE, SPLICE
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

RATE = 16_000  # the rate of the FMA pack and of everything the eval set stores
# libsndfile's LAME level for a constant bitrate at 16 kHz mono, measured (soundfile 0.14).
MP3_LEVEL = {128: 0.2, 64: 0.65, 24: 0.9}
FADE_S = 0.05


@dataclass
class Span:
    """query_start_s of the result is parent_start_s of the reference (time_scale: tempo)."""

    query_start_s: float
    parent_start_s: float
    length_s: float
    time_scale: float = 1.0


@dataclass
class Applied:
    wave: np.ndarray
    rate: int
    spans: list[Span] = field(default_factory=list)
    detail: str = ""


def resample(wave: np.ndarray, rate: int, target: int) -> np.ndarray:
    if rate == target:
        return wave.astype(np.float32)
    ratio = Fraction(target, rate)
    return resample_poly(wave, ratio.numerator, ratio.denominator).astype(np.float32)


def mp3_roundtrip(wave: np.ndarray, rate: int, kbps: int) -> np.ndarray:
    buffer = io.BytesIO()
    sf.write(buffer, np.clip(wave, -1, 1), rate, format="MP3", bitrate_mode="CONSTANT",
             compression_level=MP3_LEVEL[kbps])
    buffer.seek(0)
    return sf.read(buffer, dtype="float32")[0]


def to_flac(wave: np.ndarray, rate: int) -> bytes:
    buffer = io.BytesIO()
    sf.write(buffer, np.clip(wave, -1, 1), rate, format="FLAC", subtype="PCM_16")
    return buffer.getvalue()


def fit_peak(wave: np.ndarray, peak: float = 0.97) -> np.ndarray:
    top = float(np.max(np.abs(wave))) if len(wave) else 0.0
    return (wave * (peak / top) if top > peak else wave).astype(np.float32)


def add_noise(wave: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    power = float(np.mean(wave**2)) / 10 ** (snr_db / 10)
    return (wave + rng.normal(0.0, math.sqrt(power), len(wave))).astype(np.float32)


def equalize(wave: np.ndarray, rate: int) -> np.ndarray:
    """Low cut at 200 Hz and about +6 dB above 4 kHz."""
    low = butter(2, 200, btype="highpass", fs=rate, output="sos")
    high = butter(2, 4000, btype="highpass", fs=rate, output="sos")
    cut = sosfilt(low, wave)
    return (cut + sosfilt(high, cut)).astype(np.float32)


def reverb(wave: np.ndarray, rate: int, rng: np.random.Generator, wet: float = 0.3) -> np.ndarray:
    """A small room: exponentially decaying noise as the impulse response."""
    t = np.arange(int(0.4 * rate)) / rate
    ir = rng.normal(size=t.size) * np.exp(-t / 0.12)
    ir /= np.sqrt(np.sum(ir**2))
    tail = fftconvolve(wave, ir)[: len(wave)]
    return ((1 - wet) * wave + wet * tail).astype(np.float32)


def pitch_shift(wave: np.ndarray, rate: int, semitones: float) -> np.ndarray:
    import librosa

    return librosa.effects.pitch_shift(wave, sr=rate, n_steps=semitones).astype(np.float32)


def time_stretch(wave: np.ndarray, factor: float) -> np.ndarray:
    """`factor` > 1 plays faster, pitch unchanged."""
    import librosa

    return librosa.effects.time_stretch(wave, rate=factor).astype(np.float32)


def crossfade_join(parts: list[np.ndarray], rate: int) -> tuple[np.ndarray, list[int]]:
    """Concatenate with short crossfades; also the start sample of every part in the result."""
    n = int(FADE_S * rate)
    out, starts = parts[0].copy(), [0]
    for part in parts[1:]:
        fade = np.linspace(0, 1, n, dtype=np.float32)
        out[-n:] = out[-n:] * (1 - fade) + part[:n] * fade
        starts.append(len(out) - n)
        out = np.concatenate([out, part[n:]])
    return out, starts


def _offset(rng: np.random.Generator, spare_s: float) -> float:
    """A start that is not the opening (a different part of the song)."""
    return float(rng.uniform(0.1 * spare_s, spare_s)) if spare_s > 0 else 0.0


def apply(name: str, wave: np.ndarray, rate: int, rng: np.random.Generator,
          partner: tuple[np.ndarray, int] | None = None) -> Applied:
    """One named transform of the frozen case list. `partner` is needed by mixes and splices."""
    seconds = len(wave) / rate
    whole = [Span(0.0, 0.0, seconds)]
    if name in EXACT_COPIES or name == "pack_like":
        spec = PACK_LIKE if name == "pack_like" else EXACT_COPIES[name]
        mono = resample(wave, rate, spec.get("rate", rate))
        kbps = spec.get("kbps")
        out = mp3_roundtrip(mono, spec.get("rate", rate), kbps) if kbps and kbps in MP3_LEVEL \
            else mono
        return Applied(out, spec.get("rate", rate), whole, str(spec))
    if name not in {*ALTERED_COPIES, *MIXES, *SPLICE}:
        raise KeyError(f"unknown transform {name}")
    if name.startswith("speed"):
        factor = ALTERED_COPIES[name]["speed"]
        out = resample_poly(wave, 100, round(100 * factor)).astype(np.float32)  # pitch moves too
        return Applied(out, rate, [Span(0.0, 0.0, len(out) / rate, 1 / factor)], f"x{factor}")
    if name.startswith("pitch"):
        steps = ALTERED_COPIES[name]["semitones"]
        return Applied(pitch_shift(wave, rate, steps), rate, whole, f"{steps:+d} semitones")
    if name.startswith("stretch"):
        factor = ALTERED_COPIES[name]["stretch"]
        out = time_stretch(wave, factor)
        return Applied(out, rate, [Span(0.0, 0.0, len(out) / rate, 1 / factor)], f"x{factor}")
    if name.startswith("excerpt"):
        length = ALTERED_COPIES[name]["excerpt_s"]
        start = _offset(rng, seconds - length)
        cut = wave[int(start * rate): int((start + length) * rate)]
        detail = f"{length} s from {start:.1f}"
        return Applied(cut, rate, [Span(0.0, start, len(cut) / rate)], detail)
    if name.startswith("noise"):
        snr = ALTERED_COPIES[name]["noise_snr_db"]
        return Applied(add_noise(wave, snr, rng), rate, whole, f"{snr} dB SNR")
    if name == "eq":
        return Applied(equalize(wave, rate), rate, whole, "200 Hz low cut, +6 dB above 4 kHz")
    if name == "reverb":
        return Applied(reverb(wave, rate, rng), rate, whole, "room, wet 0.3")
    if name == "lowpass4k":
        sos = butter(4, ALTERED_COPIES[name]["lowpass_hz"], btype="lowpass", fs=rate, output="sos")
        return Applied(sosfilt(sos, wave).astype(np.float32), rate, whole, "4 kHz low-pass")
    if partner is None:
        raise ValueError(f"{name} needs a partner track")
    host = resample(partner[0], partner[1], rate)
    if name in MIXES:  # the reference under the other track, over the length of the shorter
        gain = 10 ** (MIXES[name]["reference_db"] / 20)
        n = min(len(wave), len(host))
        out = host.copy()
        out[:n] += gain * wave[:n]
        return Applied(fit_peak(out), rate, [Span(0.0, 0.0, n / rate)], f"{MIXES[name]} under host")
    length = SPLICE[name]["length_s"]  # splice10
    src = _offset(rng, seconds - length)
    dst = float(rng.uniform(0.1, 0.9) * max(len(host) / rate - length, 0.0))
    piece = wave[int(src * rate): int((src + length) * rate)].copy()
    out = host.copy()
    a, b = int(dst * rate), int(dst * rate) + len(piece)
    n = int(FADE_S * rate)
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    piece[:n] *= ramp
    piece[-n:] *= ramp[::-1]
    out[a:b] = out[a:b] * 0.0 + piece
    return Applied(fit_peak(out), rate, [Span(dst, src, len(piece) / rate)],
                   f"{length} s from {src:.1f} into {dst:.1f}")
