"""Stage E: the melody of a recording as a row of intervals, and how well two rows line up.

Basic Pitch (Apache-2.0, its ONNX model) writes the notes of a recording. The melody line is the
highest note of every onset (a group of notes that start within `MELODY_GAP_S` of each other:
the "skyline"), and what is compared is the step between two neighbours in semitones, clipped to
`MELODY_CLIP`. That leaves no absolute pitch (another key does not matter) and no duration
(another tempo matters little). Two rows are compared by local alignment (Smith-Waterman): the
score of their best-matching stretch, so a short query finds its place in a whole track.

This is the melody of a **mix**, not of a voice: the highest note of a band is often not the tune.
The plan asks for the vocals stem; stage C gives it where it runs (docs/evaluation/audio_cover.md
says what the full mix achieved). Needs the `audio-synth` extra and `basic-pitch`, which
scripts/setup_audio.sh installs outside the lock (it asks for TensorFlow).
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import MELODY_CLIP, MELODY_GAP_S
from music_rights_agent.audio.spread import spread

MATCH, MISMATCH, GAP = 2.0, -1.0, 1.0  # the alignment's scores (a gap costs as much as a miss)
INDEX_FILE = "melody.npz"


@dataclass(frozen=True)
class MelodyMatch:
    reference_id: str
    score: float  # best alignment score per interval of the query
    z: float  # standard deviations above what the other references score for this query


@lru_cache(maxsize=1)
def load_model():
    import basic_pitch
    from basic_pitch.inference import Model

    return Model(Path(basic_pitch.__file__).parent / "saved_models/icassp_2022/nmp.onnx")


def notes(wave: np.ndarray, rate: int) -> list[tuple[float, float, int]]:
    """(start s, end s, MIDI pitch) of the notes Basic Pitch hears, in memory (no file is written;
    the package's `predict` reads a path, so its steps are called one by one)."""
    from basic_pitch import inference, note_creation
    from basic_pitch.inference import AUDIO_SAMPLE_RATE, FFT_HOP

    audio = embed.resample(np.asarray(wave, dtype=np.float32), rate, AUDIO_SAMPLE_RATE)
    overlap = 30 * FFT_HOP  # the package's own overlap of 30 frames
    hop = inference.AUDIO_N_SAMPLES - overlap
    padded = np.concatenate([np.zeros(overlap // 2, dtype=np.float32), audio])
    model, parts = load_model(), {"note": [], "onset": [], "contour": []}
    for window, _ in inference.window_audio_file(padded, hop):
        for key, value in model.predict(np.expand_dims(window, 0)).items():
            parts[key].append(value)
    output = {
        k: inference.unwrap_output(np.concatenate(v), len(audio), 30) for k, v in parts.items()
    }
    minimum = int(np.round(127.70 / 1000 * (AUDIO_SAMPLE_RATE / FFT_HOP)))
    _, events = note_creation.model_output_to_notes(
        output, onset_thresh=0.5, frame_thresh=0.3, min_note_len=minimum, melodia_trick=True,
    )
    return sorted((float(s), float(e), int(p)) for s, e, p, _, _ in events)


def intervals(found: list[tuple[float, float, int]]) -> np.ndarray:
    """The melody line's steps in semitones (int8), clipped to +-MELODY_CLIP."""
    line, last = [], -1e9
    for start, _, pitch in sorted(found, key=lambda n: (n[0], -n[2])):
        if start - last > MELODY_GAP_S:  # the first (highest) note of an onset group
            line.append(pitch)
            last = start
    return np.clip(np.diff(np.array(line, dtype=np.int16)), -MELODY_CLIP, MELODY_CLIP).astype(
        np.int8
    )


def align(query: np.ndarray, reference: np.ndarray) -> float:
    """Local alignment score of two interval rows (best stretch), per interval of the query.
    One row of the matrix per query step, vectorised over the reference; the horizontal gaps of a
    row come from one running maximum."""
    if len(query) == 0 or len(reference) == 0:
        return 0.0
    columns = np.arange(len(reference) + 1)
    row, best = np.zeros(len(reference) + 1), 0.0
    for step in query:
        diagonal = row[:-1] + np.where(reference == step, MATCH, MISMATCH)
        fresh = np.concatenate(([0.0], np.maximum(0.0, np.maximum(diagonal, row[1:] - GAP))))
        row = np.maximum.accumulate(fresh + GAP * columns) - GAP * columns  # left gaps too
        best = max(best, float(row.max()))
    return best / len(query)


class MelodyIndex:
    """The interval row of every reference; saved as one .npz (no pickle) and an index file."""

    def __init__(self, names: list[str] | None = None, rows: list[np.ndarray] | None = None):
        self.names = names or []
        self.rows = rows or []

    def add(self, name: str, row: np.ndarray) -> None:
        self.names.append(name)
        self.rows.append(row.astype(np.int8))

    def search(self, query: np.ndarray, top: int = 3) -> list[MelodyMatch]:
        if not self.names:
            return []
        raw = {n: align(query, r) for n, r in zip(self.names, self.rows, strict=True)}
        scored = spread(raw)
        best = sorted(scored, key=scored.get, reverse=True)[:top]
        return [MelodyMatch(n, raw[n], scored[n]) for n in best]

    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        lengths = np.array([len(r) for r in self.rows], dtype=np.int64)
        flat = np.concatenate(self.rows) if self.rows else np.zeros(0, dtype=np.int8)
        np.savez_compressed(folder / INDEX_FILE, lengths=lengths, flat=flat)
        (folder / "melody.json").write_text(json.dumps({"names": self.names}), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "MelodyIndex":
        names = json.loads((folder / "melody.json").read_text(encoding="utf-8"))["names"]
        with np.load(folder / INDEX_FILE, allow_pickle=False) as data:
            lengths, flat = data["lengths"], data["flat"]
        if len(lengths) != len(names) or int(lengths.sum()) != len(flat):
            raise ValueError("the melody index does not match its names")
        return cls(names, list(np.split(flat, np.cumsum(lengths)[:-1])))
