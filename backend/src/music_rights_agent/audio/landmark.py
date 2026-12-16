"""Stage B: landmark fingerprints (Wang 2003) with audfprint: "does a stretch of this audio match
a stretch of a reference recording", with the time ranges.

Peaks of the spectrogram are paired into landmarks, hashed, and a query votes for the time offset
at which the hashes of a reference line up. It survives MP3, EQ, noise, a reference under another
track, short excerpts; it does not survive a pitch or tempo change, a cover or a new recording
(docs/evaluation/audio_landmark_spike.md). The library is audfprint, vendored (vendor/audfprint/);
this module only feeds it waveforms and keeps the index. Pure numpy and scipy (extra `audio`).

The score is a count of aligned hashes: it grows with the length of the shared stretch, and a
different track also gets a few (a baseline of about 4, up to 14 of 100 negatives on the dev
tracks). Turning a score into "weak" or "strong" is the job of the bands, measured on the frozen
evaluation, not decided here. The index is saved as .npy arrays and JSON: no pickle.
"""

import json
import math
from pathlib import Path

import numpy as np

from music_rights_agent.audio.constants import (
    LANDMARK_DENSITY,
    LANDMARK_DEPTH,
    LANDMARK_FRAME_S,
    LANDMARK_HASHBITS,
    LANDMARK_MAXTIME,
    LANDMARK_MIN_AUDIO_S,
    LANDMARK_MIN_COUNT,
    LANDMARK_RATE,
    VENDORED_AUDFPRINT_COMMIT,
)
from music_rights_agent.audio.vendor.audfprint import audfprint_analyze, audfprint_match, hash_table
from music_rights_agent.schemas.audio import LandmarkMatch

INDEX_FORMAT = 1
ARRAYS = ("table", "counts", "hashesperid")


def to_landmark_rate(wave: np.ndarray, rate: int) -> np.ndarray:
    """Mono float32 at the rate the analyzer expects."""
    from scipy.signal import resample_poly

    if rate == LANDMARK_RATE:
        return wave.astype(np.float32)
    divisor = math.gcd(LANDMARK_RATE, rate)
    return resample_poly(wave, LANDMARK_RATE // divisor, rate // divisor).astype(np.float32)


class LandmarkIndex:
    """Hashes of reference recordings, and the vote of a query against them."""

    def __init__(
        self,
        density: float = LANDMARK_DENSITY,
        hashbits: int = LANDMARK_HASHBITS,
        depth: int = LANDMARK_DEPTH,
        maxtime: int = LANDMARK_MAXTIME,
        min_count: int = LANDMARK_MIN_COUNT,
    ) -> None:
        self.density = density
        self.analyzer = audfprint_analyze.Analyzer(density=density)
        self.table = hash_table.HashTable(hashbits=hashbits, depth=depth, maxtime=maxtime)
        self.matcher = audfprint_match.Matcher()
        self.matcher.threshcount = min_count
        self.matcher.find_time_range = True  # the span of the query that matched

    @property
    def names(self) -> list[str]:
        return [n for n in self.table.names if n is not None]

    def hashes(self, wave: np.ndarray, rate: int) -> np.ndarray:
        """Rows of (time frame, hash) for mono audio; empty if it is too short or too quiet."""
        if len(wave) < LANDMARK_MIN_AUDIO_S * rate:
            return np.zeros((0, 2), np.int32)
        low = to_landmark_rate(wave, rate)
        peaks = self.analyzer.find_peaks(low, LANDMARK_RATE)
        if len(peaks) == 0:
            return np.zeros((0, 2), np.int32)
        return np.asarray(audfprint_analyze.landmarks2hashes(self.analyzer.peaks2landmarks(peaks)))

    def add(self, name: str, wave: np.ndarray, rate: int) -> int:
        """Index a reference recording under `name`; returns how many hashes it gave."""
        if name in self.table.names:
            raise ValueError(f"{name} is already in the index")
        limit_s = 2**self.table.maxtimebits * LANDMARK_FRAME_S
        if len(wave) / rate >= limit_s:  # later times would wrap around and vote at wrong offsets
            raise ValueError(f"{name} is longer than the index can time-stamp ({limit_s:.0f} s)")
        found = self.hashes(wave, rate)
        self.table.store(name, found)
        return len(found)

    def query(self, wave: np.ndarray, rate: int, top: int = 3) -> list[LandmarkMatch]:
        """The references that line up with the audio, best first (at most `top`, one each)."""
        found = self.hashes(wave, rate)
        if len(found) == 0 or not self.names:
            return []
        rows = self.matcher.match_hashes(self.table, found)
        matches: list[LandmarkMatch] = []
        for row in rows:  # sorted by count, several alignments of one reference may appear
            ref_id, count, offset, _raw, _rank, first, last = (int(v) for v in row)
            name = self.table.names[ref_id]
            if name is None or any(m.reference_id == name for m in matches):
                continue
            matches.append(LandmarkMatch(
                reference_id=name, score=count, query_hashes=len(found),
                offset_s=round(offset * LANDMARK_FRAME_S, 3),
                query_start_s=round(first * LANDMARK_FRAME_S, 3),
                query_end_s=round(last * LANDMARK_FRAME_S, 3),
                reference_start_s=round((first + offset) * LANDMARK_FRAME_S, 3),
                reference_end_s=round((last + offset) * LANDMARK_FRAME_S, 3)))
            if len(matches) == top:
                break
        return matches

    def stats(self) -> dict[str, float | int]:
        """Size and fill of the table. A bucket holds `depth` entries; once it is full, audfprint
        keeps a random sample of what arrives (reservoir), so `dropped_share` is the part of the
        evidence that is missing (and a build that overflows is not reproducible)."""
        counts = self.table.counts.astype(np.int64)
        kept = np.minimum(counts, self.table.depth)
        return {
            "tracks": len(self.names),
            "hashes": int(counts.sum()),
            "dropped_share": round(float(1 - kept.sum() / max(counts.sum(), 1)), 4),
            "full_buckets_share": round(float((counts >= self.table.depth).mean()), 4),
            "mean_fill": round(float(kept.mean() / self.table.depth), 4),
            "table_mb": round(self.table.table.nbytes / 2**20),
        }

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        for name in ARRAYS:
            np.save(directory / f"{name}.npy", getattr(self.table, name), allow_pickle=False)
        meta = {"format": INDEX_FORMAT, "audfprint_commit": VENDORED_AUDFPRINT_COMMIT,
                "names": self.table.names, "hashbits": self.table.hashbits,
                "depth": self.table.depth, "maxtimebits": self.table.maxtimebits,
                "density": self.density, "min_count": self.matcher.threshcount}
        (directory / "index.json").write_text(json.dumps(meta), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> "LandmarkIndex":
        meta = json.loads((directory / "index.json").read_text(encoding="utf-8"))
        if meta["format"] != INDEX_FORMAT or meta["audfprint_commit"] != VENDORED_AUDFPRINT_COMMIT:
            raise ValueError("this index was built by another version: rebuild it")
        index = cls(meta["density"], meta["hashbits"], meta["depth"],
                    2 ** meta["maxtimebits"], meta["min_count"])
        for name in ARRAYS:
            setattr(index.table, name, np.load(directory / f"{name}.npy", allow_pickle=False))
        index.table.names = meta["names"]
        return index
