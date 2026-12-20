"""SYNTHETIC covers: a track's notes (Basic Pitch) played again on an instrument made in numpy.

A real cover is a new performance of the same song. This is the closest thing that can be made
from licensed tracks by code: the notes that Basic Pitch hears in a stretch of the track (melody
and chords, no drums, no singing as such) are played by a plain additive synthesizer, with another
timbre, in the same or another key, at the same or another tempo. What stays is the melody and the
harmony; what goes is the recording. It is not a human cover: it has no new arrangement, no
rhythm section and no singer. Reports say "synthetic cover" for that reason.

Basic Pitch runs through its ONNX model (extra `audio-synth`, then
`uv pip install --no-deps basic-pitch==0.4.0`: the package asks for TensorFlow, which this lock
cannot take). The model is small; the transcription of a minute takes a few seconds on the CPU.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from audio_set_transforms import RATE

COVER_S = 60.0  # the stretch that is transcribed
MIN_NOTE_S, MAX_NOTE_S = 0.12, 4.0


@dataclass(frozen=True)
class Note:
    start: float
    end: float
    pitch: int  # MIDI number
    velocity: float  # 0..1


@dataclass(frozen=True)
class Variant:
    instrument: str
    semitones: int = 0
    tempo: float = 1.0  # > 1 plays faster


# name -> how the cover differs. Rotated over the covers so every variant is well represented.
VARIANTS: dict[str, Variant] = {
    "organ": Variant("organ"),
    "pluck_up2": Variant("pluck", semitones=2),
    "square_slow": Variant("square", tempo=0.9),
    "bell_down3_fast": Variant("bell", semitones=-3, tempo=1.1),
}
# harmonic amplitudes, attack and release in s, decay time constant in s (None: sustained)
INSTRUMENTS: dict[str, dict] = {
    "organ": {"partials": [(1, 1.0), (2, 0.5), (3, 0.33), (4, 0.25)], "attack": 0.02,
              "release": 0.06, "decay": None},
    "pluck": {"partials": [(1, 1.0), (2, 0.6), (3, 0.4), (4, 0.3), (5, 0.2)], "attack": 0.004,
              "release": 0.05, "decay": 0.45},
    "square": {"partials": [(n, 1 / n) for n in (1, 3, 5, 7, 9, 11)], "attack": 0.01,
               "release": 0.08, "decay": None},
    "bell": {"partials": [(1, 1.0), (2.76, 0.6), (5.4, 0.4), (8.93, 0.25)], "attack": 0.002,
             "release": 0.1, "decay": 1.2},
}


def model_path() -> Path:
    import basic_pitch

    return Path(basic_pitch.__file__).parent / "saved_models/icassp_2022/nmp.onnx"


def load_model():
    from basic_pitch.inference import Model

    return Model(model_path())


def transcribe(model, wave: np.ndarray, scratch: Path) -> list[Note]:
    """The notes Basic Pitch hears in `wave` (16 kHz mono), with default thresholds."""
    from basic_pitch.inference import predict

    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        path = Path(tmp) / "stretch.wav"
        sf.write(path, wave, RATE, subtype="PCM_16")
        _, _, events = predict(path, model)
    notes = [Note(float(s), float(e), int(p), float(a)) for s, e, p, a, _ in events]
    return sorted(notes, key=lambda n: (n.start, n.pitch))


def _tone(freq: float, seconds: float, spec: dict) -> np.ndarray:
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    wave = np.zeros(n)
    for ratio, amp in spec["partials"]:
        if freq * ratio < RATE / 2:
            wave += amp * np.sin(2 * np.pi * freq * ratio * t)
    env = np.minimum(1.0, t / spec["attack"])
    if spec["decay"]:
        env *= np.exp(-t / spec["decay"])
    release = min(spec["release"], seconds / 2)
    env[t > seconds - release] *= np.clip((seconds - t[t > seconds - release]) / release, 0, 1)
    return wave * env


def render(notes: list[Note], variant: Variant) -> np.ndarray:
    """Play the notes on the variant's instrument (key and tempo as the variant says)."""
    spec = INSTRUMENTS[variant.instrument]
    scale = 1 / variant.tempo
    length = max((n.end for n in notes), default=0.0) * scale + 1.0
    out = np.zeros(int(length * RATE) + 1)
    for note in notes:
        seconds = min(max((note.end - note.start) * scale, MIN_NOTE_S), MAX_NOTE_S)
        freq = 440.0 * 2 ** ((note.pitch + variant.semitones - 69) / 12)
        tone = _tone(freq, seconds, spec) * (0.3 + 0.7 * note.velocity)
        a = int(note.start * scale * RATE)
        out[a: a + len(tone)] += tone
    top = float(np.max(np.abs(out)))
    return (out * (0.9 / top) if top > 0 else out).astype(np.float32)
