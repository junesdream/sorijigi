"""SONICS SpecTTTra, the detector of stage F: how likely is a track typical Suno or Udio output?

Wraps the vendored inference code (audio/vendor/sonics). The recipe is the one of the SONICS
repository's evaluation: audio at 16 kHz, one crop of `max_time` seconds (zero-padded at the end
when shorter, else the stretch that starts at three quarters of the slack), divided by its
standard deviation. A track is scored on that one crop; the model never sees the rest.

**The resampler matters.** The same 48 kHz file scored 0.12 with soxr (librosa's default, the
authors' demo) and 0.47 with scipy's `resample_poly`; the score follows the high band near 8 kHz.
So `prepare` uses soxr, and an evaluation must say how its 16 kHz audio was made.

The weights are a pickle: they come only from the pinned revisions of audio/constants.py, are
checked against their SHA-256 and loaded with `weights_only=True`. Needs the `audio` extra
(torch, huggingface_hub); nothing here runs at import time.
"""

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from music_rights_agent.audio.constants import SONICS_RATE, SONICS_REPO, SONICS_VARIANTS


@dataclass(frozen=True)
class Scored:
    score: float  # probability (0 to 1) that the track is synthetic, for this stretch only
    window_start_s: float  # the stretch of the track the model saw (the rest was not scored)
    window_end_s: float
    track_seconds: float


def crop_bounds(n: int, length: int) -> tuple[int, int]:
    """The repository's validation rule: the whole track (padded later) when it is not longer
    than the model's input, else the stretch that starts at 3/4 of the slack."""
    if n <= length:
        return 0, n
    start = int((n - length) / 4 * 3)
    return start, start + length


def crop_or_pad(wave: np.ndarray, length: int) -> np.ndarray:
    start, end = crop_bounds(len(wave), length)
    return np.pad(wave[start:end], (0, length - (end - start)))


def prepare(wave: np.ndarray, rate: int, length: int) -> np.ndarray:
    """One model input: 16 kHz, cropped or padded to `length` samples, divided by its std."""
    return _prepared(wave, rate, length)[0]


def _prepared(wave: np.ndarray, rate: int, length: int) -> tuple[np.ndarray, Scored]:
    wave = np.asarray(wave, dtype=np.float32)
    if rate != SONICS_RATE:
        import soxr  # what librosa.load(sr=16000) uses, as the SONICS demo does

        wave = soxr.resample(wave, rate, SONICS_RATE, quality="HQ")
    start, end = crop_bounds(len(wave), length)
    seen = crop_or_pad(wave, length).copy()
    seen /= max(float(np.std(seen)), 1e-6)
    return seen, Scored(0.0, start / SONICS_RATE, end / SONICS_RATE, len(wave) / SONICS_RATE)


_MPS_PROBE = (
    "import torch; l = torch.nn.Linear(8, 8).to('mps'); l(torch.randn(4, 8, device='mps')).cpu()"
)


@lru_cache(maxsize=1)
def mps_usable() -> bool:
    """Whether a matrix product runs on Apple's MPS. It is tried in a child process: on macOS 14
    with this PyTorch every nn.Linear aborts the whole process (an Objective-C exception that no
    try/except sees), so the probe must not run in ours."""
    try:
        done = subprocess.run([sys.executable, "-c", _MPS_PROBE], capture_output=True,
                              timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def pick_device(wanted: str = "auto") -> str:
    """cuda, else mps (if it works here), else cpu; an explicit choice that cannot run is cpu."""
    import torch

    if wanted == "auto":
        wanted = "cuda" if torch.cuda.is_available() else "mps"
    if wanted == "cuda" and torch.cuda.is_available():
        return "cuda"
    if wanted == "mps" and torch.backends.mps.is_available() and mps_usable():
        return "mps"
    return "cpu"


def _verified_weights(variant: str) -> tuple[str, str]:
    """(config.json, pytorch_model.bin) of the pinned revision; the weights' hash is checked."""
    from huggingface_hub import hf_hub_download

    revision, sha256 = SONICS_VARIANTS[variant]
    repo = SONICS_REPO.format(variant=variant)
    config = hf_hub_download(repo, "config.json", revision=revision)
    weights = hf_hub_download(repo, "pytorch_model.bin", revision=revision)
    digest = hashlib.sha256()
    with open(weights, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != sha256:
        raise ValueError(f"{repo}@{revision[:7]}: pytorch_model.bin does not match its SHA-256")
    return config, weights


@dataclass
class Detector:
    variant: str
    device: str
    model: object
    samples: int  # model input length

    @property
    def revision(self) -> str:
        return f"sonics-spectttra-{self.variant}@{SONICS_VARIANTS[self.variant][0][:7]}"

    def assess(self, wave: np.ndarray, rate: int) -> Scored:
        """Score the one stretch of the recipe and say which stretch it was."""
        import torch

        seen, where = _prepared(wave, rate, self.samples)
        batch = torch.from_numpy(seen).unsqueeze(0)
        try:
            score = self._run(batch)
        except (RuntimeError, NotImplementedError):
            if self.device == "cpu":
                raise
            self.model.to("cpu")  # an operation this device lacks: the CPU does it
            self.device = "cpu"
            score = self._run(batch)
        return Scored(score, where.window_start_s, where.window_end_s, where.track_seconds)

    def score(self, wave: np.ndarray, rate: int) -> float:
        return self.assess(wave, rate).score

    def _run(self, batch) -> float:
        import torch

        with torch.inference_mode():
            logit = self.model(batch.to(self.device))
        return float(torch.sigmoid(logit.float().cpu()).item())


@lru_cache(maxsize=3)  # the evaluation compares variants; the app loads one
def load_detector(variant: str, device: str = "auto") -> Detector:
    import torch

    from music_rights_agent.audio.vendor.sonics import from_config

    config_path, weights_path = _verified_weights(variant)
    with open(config_path, encoding="utf-8") as handle:
        config = json.load(handle)
    model = from_config(config)
    state = torch.load(weights_path, map_location="cpu", weights_only=True)
    model.load_state_dict(state, strict=True)  # a wrong or missing key is an error
    where = pick_device(device)
    model.to(where)
    return Detector(variant, where, model, int(config["audio"]["max_time"] * SONICS_RATE))


if __name__ == "__main__":  # downloads and checks the weights, says where they run
    from music_rights_agent.audio.constants import DETECTOR_VARIANT
    from music_rights_agent.config import get_settings

    found = load_detector(DETECTOR_VARIANT, get_settings().audio_device)
    print(f"{found.revision} on {found.device}: weights match their SHA-256")
