"""Discogs-VINet embeddings for cover identification (stage D v2, non-commercial).

The model (vendor/vinet, MIT) maps a CQT to one 512-d unit vector; two versions of the same work
lie close. Features as upstream's `InferenceDataset`: mono at 22.05 kHz, CQT (hop 512, 84 bins),
magnitude, float16 round trip, zero-padded to the context length when shorter, averaged over 20
frames, scaled to [0, 1]. The checkpoint (a pickle) is downloaded once from the pinned commit to
~/.cache/music_rights_agent/vinet/<commit>/, its SHA-256 is checked before every load and it is
read with `torch.load(weights_only=True)`. CPU; no other weights are ever loaded.
"""

import hashlib
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np

from music_rights_agent.audio.constants import (
    VINET_BINS,
    VINET_CHUNK_HOP_S,
    VINET_CHUNK_S,
    VINET_COMMIT,
    VINET_CONTEXT,
    VINET_DOWNSAMPLE,
    VINET_HOP,
    VINET_RATE,
    VINET_SHA256,
    VINET_URL,
)

CACHE = Path.home() / ".cache/music_rights_agent/vinet" / VINET_COMMIT


def revision() -> str:
    return f"discogs-vinet-mirex@{VINET_COMMIT[:7]}"


def _verified_checkpoint() -> Path:
    path = CACHE / "model_checkpoint.pth"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        urllib.request.urlretrieve(VINET_URL.format(commit=VINET_COMMIT), partial)  # noqa: S310
        partial.rename(path)
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != VINET_SHA256:
        raise ValueError(f"{path} does not match the pinned SHA-256 of Discogs-VINet")
    return path


@lru_cache(maxsize=1)
def load_model():
    import torch

    from music_rights_agent.audio.vendor.vinet import CQTNet

    checkpoint = torch.load(_verified_checkpoint(), map_location="cpu", weights_only=True)
    model = CQTNet(ch_in=40, ch_out=512, l2_normalize=True)
    model.load_state_dict(checkpoint["model_state_dict"], strict=True)
    return model.eval()


def cqt(wave: np.ndarray, rate: int) -> np.ndarray:
    """(84, T) scaled CQT of a mono wave, as the model was trained on."""
    import librosa
    import soxr

    audio = soxr.resample(wave.astype(np.float32), rate, VINET_RATE) if rate != VINET_RATE \
        else wave.astype(np.float32)
    spec = np.abs(librosa.cqt(y=audio, sr=VINET_RATE, hop_length=VINET_HOP, n_bins=VINET_BINS,
                              bins_per_octave=12)).T  # (T, F)
    spec = spec.astype(np.float16).astype(np.float32)
    if spec.shape[0] < VINET_CONTEXT:
        spec = np.pad(spec, ((0, VINET_CONTEXT - spec.shape[0]), (0, 0)))
    frames = spec.shape[0] // VINET_DOWNSAMPLE
    spec = spec[: frames * VINET_DOWNSAMPLE].reshape(frames, VINET_DOWNSAMPLE, -1).mean(axis=1)
    spec = np.maximum(spec, 0)
    spec /= spec.max() + 1e-6
    return spec.T


def embed(wave: np.ndarray, rate: int) -> np.ndarray:
    """The track-level embedding (512, unit length)."""
    import torch

    with torch.inference_mode():
        x = torch.from_numpy(cqt(wave, rate)).unsqueeze(0).unsqueeze(0)
        return load_model()(x)[0].numpy()


def embed_chunks(wave: np.ndarray, rate: int) -> np.ndarray:
    """(N, 512): one embedding per VINET_CHUNK_S stretch every VINET_CHUNK_HOP_S (at least one)."""
    size, hop = VINET_CHUNK_S * rate, VINET_CHUNK_HOP_S * rate
    starts = range(0, max(1, len(wave) - size + hop), hop)
    return np.stack([embed(wave[s: s + size], rate) for s in starts])
