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
    "A2": "clear",  # AudD: "Commercial use is allowed on all paid plans"; own switch, paid
    "B": "clear",  # landmark fingerprints, audfprint (MIT)
    "C": "noncommercial",  # Demucs weights: no licence text found
    "D": "noncommercial",  # Essentia: AGPL framed as non-commercial (no model file is used)
    "E": "clear",  # Basic Pitch (Apache-2.0)
    "F": "noncommercial",  # SONICS: trained on a CC BY-NC dataset
    "G": "clear",  # CLAP (Apache-2.0)
}


def stems_wanted(settings: Settings) -> bool:
    """Whether stage C is offered (on top of `allowed`). `auto` is on only where a GPU does the
    split: it takes about a minute on the CPU, 10 to 15 s on MPS (docs/evaluation/audio_device.md).
    It may start the MPS probe (a child process, once per process): call it off the event loop."""
    if settings.audio_stems != "auto":
        return settings.audio_stems == "on"
    try:
        from music_rights_agent.audio.detector import pick_device

        return pick_device(settings.audio_device) != "cpu"
    except ModuleNotFoundError:  # no torch: no split either
        return False


def recognition_on(settings: Settings) -> bool:
    """Whether stage A2 runs: a service is named and its token is set. It is the only stage that
    sends audio (excerpts) off the server, which GET /health tells the upload form."""
    return (allowed("A2", settings) and settings.audio_recognition == "audd"
            and bool(settings.audd_api_token.get_secret_value()))


def allowed(stage: str, settings: Settings) -> bool:
    """Whether the stage may run with these settings. An unknown stage is a bug, not a no."""
    return LICENCE_CLASS[stage] == "clear" or settings.audio_noncommercial
