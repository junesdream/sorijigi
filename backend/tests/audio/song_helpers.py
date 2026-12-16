"""A synthetic "song" for the fingerprint tests: random notes with harmonics, no audio file."""

import numpy as np

RATE = 16_000


def song(seed: int, seconds: int = 40) -> np.ndarray:
    """Two random notes every quarter second, three harmonics, a little noise."""
    rng = np.random.default_rng(seed)
    out = np.zeros(seconds * RATE)
    t = np.arange(RATE // 4) / RATE
    for step in range(seconds * 4):
        for _voice in range(2):
            freq = 220 * 2 ** (rng.integers(0, 24) / 12)
            harmonics = ((1, 1), (2, 0.5), (3, 0.3))
            tone = sum(a * np.sin(2 * np.pi * freq * h * t) for h, a in harmonics)
            out[step * len(t): (step + 1) * len(t)] += 0.2 * tone * np.exp(-4 * t)
    return (out + 0.01 * rng.normal(size=len(out))).astype(np.float32)
