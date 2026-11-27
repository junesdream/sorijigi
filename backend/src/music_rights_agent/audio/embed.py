"""One embedding pipeline for the reference songs AND for uploads (they must be identical).

decode (soundfile, mono) -> 16 kHz (the reference audio is a 16 kHz pack, so uploads take the same
round trip) -> 48 kHz (CLAP's rate) -> 10 s windows -> mean -> L2-normalize. CPU only, one
embedding at a time. torch and transformers are imported lazily, on the first embedding.
"""

import math
import threading
from functools import lru_cache
from typing import Any, BinaryIO

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

from music_rights_agent.audio.constants import (
    MAX_WINDOWS,
    MIN_AUDIO_S,
    MIN_TAIL_S,
    MODEL_ID,
    MODEL_RATE,
    MODEL_REVISION,
    REF_RATE,
    WINDOW_S,
)

_lock = threading.Lock()  # one embedding at a time (RAM, CPU)


def decode_mono(source: str | BinaryIO | Any) -> tuple[np.ndarray, int]:
    """Decode a file path or file object to a mono float32 waveform and its sample rate."""
    data, rate = sf.read(source, dtype="float32", always_2d=True)
    return data.mean(axis=1), rate


def resample(wave: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
    if from_rate == to_rate:
        return wave
    divisor = math.gcd(from_rate, to_rate)
    return resample_poly(wave, to_rate // divisor, from_rate // divisor).astype(np.float32)


def to_model_rate(wave: np.ndarray, rate: int) -> np.ndarray:
    """The shared signal path: any rate -> 16 kHz -> 48 kHz."""
    return resample(resample(wave, rate, REF_RATE), REF_RATE, MODEL_RATE)


def split_windows(wave: np.ndarray) -> list[np.ndarray]:
    """10 s windows at the model rate; at most MAX_WINDOWS, evenly spread."""
    size = WINDOW_S * MODEL_RATE
    parts = [wave[i : i + size] for i in range(0, len(wave), size)]
    parts = [p for p in parts if len(p) >= MIN_TAIL_S * MODEL_RATE] or parts[:1]
    if len(parts) > MAX_WINDOWS:
        parts = [parts[i] for i in np.linspace(0, len(parts) - 1, MAX_WINDOWS).round().astype(int)]
    return parts


@lru_cache(maxsize=1)
def _model():
    import torch  # noqa: F401  (fail early with a clear error if the audio extra is missing)
    from transformers import ClapFeatureExtractor, ClapModel

    model = ClapModel.from_pretrained(MODEL_ID, revision=MODEL_REVISION).eval()
    extractor = ClapFeatureExtractor.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    return model, extractor


def embed_waveform(wave: np.ndarray, rate: int) -> np.ndarray:
    """L2-normalized 512-dim embedding of a mono waveform."""
    if len(wave) < MIN_AUDIO_S * rate:
        raise ValueError(f"audio is shorter than {MIN_AUDIO_S} s")
    import torch

    windows = split_windows(to_model_rate(wave, rate))
    with _lock:
        model, extractor = _model()
        inputs = extractor(windows, sampling_rate=MODEL_RATE, return_tensors="pt")
        with torch.inference_mode():
            out = model.get_audio_features(**inputs)
    vectors = out if isinstance(out, torch.Tensor) else out.pooler_output
    mean = vectors.mean(dim=0).numpy().astype(np.float32)
    return mean / np.linalg.norm(mean)


def embed_file(source: str | BinaryIO | Any) -> np.ndarray:
    wave, rate = decode_mono(source)
    return embed_waveform(wave, rate)
