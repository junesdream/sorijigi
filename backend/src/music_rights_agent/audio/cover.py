"""Stage D: does a recording have the harmony of a reference, in another recording of it?

Essentia (AGPL-3.0: the stage is `noncommercial`, docs/design/audio_licences.md) turns audio into
a chromagram (HPCP: the energy in the 12 pitch classes, frame by frame). Two songs are compared
as in cover-song identification (Serra et al. 2009): `ChromaCrossSimilarity` marks which frames
of one sound like which frames of the other (frames stacked, the key of the reference shifted to
the best fit), and `CoverSongSimilarity` is the best local alignment (Smith-Waterman) through that
matrix, so a stretch of a song finds its place in a whole track. A longer reference or a more
static track gives a higher raw score by chance, so each score is read against what the *other*
references score for the same query: standard deviations above their median (`z`).

The search is pairwise, so it works on pooled chroma (`COVER_POOL` frames averaged: about 0.5 s
per frame) and a query of at most `COVER_MAX_SECONDS`; the cost per pair is about ten
milliseconds. It finds what has the same chords in the same order, in any key. It was measured
only on computer-made covers (re-played notes, 10 % faster or slower included): what it does to a
human cover with a new arrangement is not known (docs/evaluation/audio_cover.md). Needs the
`audio-cover` extra (essentia).
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import (
    COVER_FRAME,
    COVER_HOP,
    COVER_POOL,
    COVER_RATE,
    COVER_STACK,
)
from music_rights_agent.audio.spread import spread

INDEX_FILE = "chroma.npz"


@dataclass(frozen=True)
class CoverMatch:
    reference_id: str
    score: float  # raw alignment score
    z: float  # standard deviations above the other references' median for this query


def chroma(wave: np.ndarray, rate: int, seconds: float | None = None) -> np.ndarray:
    """HPCP of the first `seconds` of a recording (all of it if None), pooled: float32 (n, 12)."""
    import essentia.standard as es

    wave = np.asarray(wave, dtype=np.float32)
    wave = embed.resample(wave[: int(seconds * rate)] if seconds else wave, rate, COVER_RATE)
    window, spectrum = es.Windowing(type="blackmanharris62"), es.Spectrum()
    peaks = es.SpectralPeaks(
        orderBy="magnitude", magnitudeThreshold=1e-5, minFrequency=20, maxFrequency=3500,
        maxPeaks=60, sampleRate=COVER_RATE,
    )
    hpcp = es.HPCP(
        size=12, referenceFrequency=440, bandPreset=False, minFrequency=20, maxFrequency=3500,
        weightType="cosine", nonLinear=False, harmonics=8, sampleRate=COVER_RATE, windowSize=1.0,
    )
    frames = []
    for frame in es.FrameGenerator(wave, frameSize=COVER_FRAME, hopSize=COVER_HOP,
                                   startFromZero=True):
        frequencies, magnitudes = peaks(spectrum(window(frame)))
        frames.append(hpcp(frequencies, magnitudes))
    return pooled(np.array(frames, dtype=np.float32).reshape(-1, 12))


def pooled(frames: np.ndarray) -> np.ndarray:
    """Average COVER_POOL neighbouring frames (a tail shorter than that is dropped)."""
    usable = len(frames) // COVER_POOL * COVER_POOL
    return frames[:usable].reshape(-1, COVER_POOL, 12).mean(axis=1).astype(np.float32)


def similarity(query: np.ndarray, reference: np.ndarray) -> float:
    """The best local alignment of the query's chroma in the reference's (raw score)."""
    import essentia.standard as es

    if len(query) <= COVER_STACK or len(reference) <= COVER_STACK:
        return 0.0
    matrix = es.ChromaCrossSimilarity(
        frameStackSize=COVER_STACK, frameStackStride=1, binarizePercentile=0.095, oti=True,
    )(query, reference)
    return float(es.CoverSongSimilarity(
        disOnset=0.5, disExtension=0.5, alignmentType="serra09", distanceType="symmetric",
    )(matrix)[1])


class CoverIndex:
    """The pooled chroma of every reference; saved as one .npz (no pickle) and an index file."""

    def __init__(self, names: list[str] | None = None, rows: list[np.ndarray] | None = None):
        self.names = names or []
        self.rows = rows or []

    def add(self, name: str, frames: np.ndarray) -> None:
        self.names.append(name)
        self.rows.append(frames.astype(np.float16))

    def scores(self, query: np.ndarray) -> dict[str, float]:
        return {n: similarity(query, r.astype(np.float32))
                for n, r in zip(self.names, self.rows, strict=True)}

    def search(self, query: np.ndarray, top: int = 3) -> list[CoverMatch]:
        if not self.names:
            return []
        raw = self.scores(query)
        z = spread(raw)
        best = sorted(z, key=z.get, reverse=True)[:top]
        return [CoverMatch(n, raw[n], z[n]) for n in best]

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        lengths = np.array([len(r) for r in self.rows], dtype=np.int64)
        flat = np.concatenate(self.rows) if self.rows else np.zeros((0, 12), dtype=np.float16)
        np.savez_compressed(folder / INDEX_FILE, lengths=lengths, flat=flat)
        (folder / "cover.json").write_text(json.dumps({"names": self.names}), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "CoverIndex":
        names = json.loads((folder / "cover.json").read_text(encoding="utf-8"))["names"]
        with np.load(folder / INDEX_FILE, allow_pickle=False) as data:
            lengths, flat = data["lengths"], data["flat"]
        if len(lengths) != len(names) or int(lengths.sum()) != len(flat):
            raise ValueError("the cover index does not match its names")
        return cls(names, list(np.split(flat, np.cumsum(lengths)[:-1])))
