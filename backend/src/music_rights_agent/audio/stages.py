"""Licence class of every audio check stage (docs/design/audio_licences.md, section 2).

`clear` stages may run in a commercial product; `noncommercial` ones depend on a service or on
weights and code whose terms say non-commercial or are unclear. They run only while
`AUDIO_NONCOMMERCIAL` is on: turning it on is the developer's statement that the use is
non-commercial (or that the licences were bought). A stage asks `allowed(...)` before it loads.
"""

from typing import Literal

from music_rights_agent.config import Settings

StageClass = Literal["clear", "noncommercial"]

LICENCE_CLASS: dict[str, StageClass] = {
    "A": "noncommercial",  # AcoustID web service: free for non-commercial use only
    "B": "clear",  # landmark fingerprints, audfprint (MIT)
    "C": "noncommercial",  # Demucs weights: no licence text found
    "D": "noncommercial",  # Essentia: AGPL framed as non-commercial, models NC
    "E": "clear",  # Basic Pitch (Apache-2.0)
    "F": "noncommercial",  # SONICS: trained on a CC BY-NC dataset
    "G": "clear",  # CLAP (Apache-2.0)
}


def allowed(stage: str, settings: Settings) -> bool:
    """Whether the stage may run with these settings. An unknown stage is a bug, not a no."""
    return LICENCE_CLASS[stage] == "clear" or settings.audio_noncommercial
