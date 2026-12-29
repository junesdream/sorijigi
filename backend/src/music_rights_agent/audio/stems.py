"""Stage C: Demucs (htdemucs) splits a mix into vocals and instrumental.

A preprocessing step with no verdict of its own: the vocals and the instrumental (drums + bass +
other, summed) are then searched like a track (landmarks, style), see audio/stage_stems.py. The
upload is mono at best, so the model gets the same channel twice; every answer is mono again.

The weights are a safetensors file (no pickle) of a pinned revision, SHA-256 checked before they
are read. The file's own metadata names the model class to import, which is why only the pinned
file is ever opened. The `demucs` package is installed by scripts/setup_audio.sh (it is not in
the lock, see pyproject.toml); nothing here runs at import time.
"""

import hashlib
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import (
    DEMUCS_RATE,
    DEMUCS_REPO,
    DEMUCS_REVISION,
    DEMUCS_SHA256,
    DEMUCS_WEIGHTS,
)

OVERLAP = 0.25  # between the model's 7.8 s segments (the package's default)


@dataclass(frozen=True)
class Stems:
    vocals: np.ndarray  # mono float32 at `rate`
    instrumental: np.ndarray
    rate: int


def revision() -> str:
    return f"htdemucs@{DEMUCS_REVISION[:7]}"


def _verified_weights() -> str:
    from huggingface_hub import hf_hub_download

    path = hf_hub_download(DEMUCS_REPO, DEMUCS_WEIGHTS, revision=DEMUCS_REVISION)
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != DEMUCS_SHA256:
        raise ValueError(f"{DEMUCS_REPO}@{DEMUCS_REVISION[:7]}: weights do not match their SHA-256")
    return path


@lru_cache(maxsize=1)
def load_model():
    """The htdemucs model, on the CPU: `apply_model` moves it to the device of the call (and
    back), so one loaded model serves every device."""
    from demucs.apply import BagOfModels
    from demucs.hf import load_safetensors_model

    model = BagOfModels([load_safetensors_model(_verified_weights())])
    return model.eval()


def separate(wave: np.ndarray, rate: int, shifts: int = 0, device: str = "cpu") -> Stems:
    """Vocals and instrumental of a mono waveform, as the demucs command line does it: the mix
    is normalised by the mean and std of its channel mean, and scaled back afterwards.

    `device` is one that works here (`detector.pick_device`: MPS is probed in a child process,
    because on some macOS versions it aborts the process). An operation that device lacks, or
    its memory running out, is a RuntimeError or NotImplementedError: the CPU then does the job."""
    import torch
    from demucs.apply import apply_model

    model = load_model()
    mix = embed.resample(wave, rate, DEMUCS_RATE).astype(np.float32)
    tensor = torch.from_numpy(mix)[None].repeat(model.audio_channels, 1)
    reference = tensor.mean(0)
    tensor = (tensor - reference.mean()) / (reference.std() + 1e-8)
    def run(where: str):
        with torch.no_grad():
            return apply_model(model, tensor[None], device=where, shifts=shifts, split=True,
                               overlap=OVERLAP, progress=False)[0]

    try:
        out = run(device)
    except (RuntimeError, NotImplementedError):
        if device == "cpu":
            raise
        out = run("cpu")
    out = out * (reference.std() + 1e-8) + reference.mean()
    sources = list(model.sources)
    vocals = out[sources.index("vocals")]
    rest = sum(out[i] for i, name in enumerate(sources) if name != "vocals")
    return Stems(vocals.mean(0).numpy().astype(np.float32),
                 rest.mean(0).numpy().astype(np.float32), DEMUCS_RATE)
