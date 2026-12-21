"""Stage C in the worker: split the upload into vocals and instrumental, search each stem.

Demucs (audio/stems.py) separates once; then stage B's search (landmarks) and stage G's search
(CLAP style) run on each stem, so a reference under another track, or a reused instrumental under
new vocals, can show up in the stem where the full mix hides it. The stems are compared with the
full-mix references (docs/evaluation/audio_stems.md says what that gained). Non-commercial class:
the htdemucs weights have no clear licence. The audio and the stems stay in memory.
Separating takes about as long as the audio, so only the first DEMUCS_MAX_SECONDS are split;
`query_seconds` says how much was searched.
"""

import io
import time

from music_rights_agent.audio import embed
from music_rights_agent.audio.constants import DEMUCS_MAX_SECONDS
from music_rights_agent.audio.stage_landmark import landmark_search
from music_rights_agent.audio.stages import allowed
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import StemHints, StemsStage


def stems_stage(data: bytes, settings: Settings) -> StemsStage:
    started = time.time()
    if not allowed("C", settings):
        return StemsStage(
            status="unavailable",
            reason="The stem split is off (the Demucs weights have no clear licence: "
                   "AUDIO_NONCOMMERCIAL).",
        )
    if settings.audio_stems == "off":
        return StemsStage(status="unavailable", reason="The stem split is off (AUDIO_STEMS).")
    try:
        from music_rights_agent.audio import stems
        from music_rights_agent.audio.detector import pick_device
        from music_rights_agent.audio.similarity import find_similar_wave

        wave, rate = embed.decode_mono(io.BytesIO(data))
        parts = stems.separate(
            wave[: DEMUCS_MAX_SECONDS * rate], rate, device=pick_device(settings.audio_device)
        )
    except ModuleNotFoundError:  # demucs, julius, einops or torch: scripts/setup_audio.sh
        return StemsStage(
            status="unavailable",
            reason="Demucs is not installed (cd backend && scripts/setup_audio.sh).",
        )
    except OSError:  # offline and not cached
        return StemsStage(status="unavailable", reason="The Demucs weights could not be loaded.")
    found, reasons = [], []
    for name, wave in (("vocals", parts.vocals), ("instrumental", parts.instrumental)):
        hints, _, reason = landmark_search(wave, parts.rate, settings)
        try:
            style = find_similar_wave(
                wave, parts.rate, settings=settings,
                style=(settings.audio_style_dir / "manifest.json").exists(),
            )
        except ModuleNotFoundError:  # the style model is not installed: B alone is still a result
            style = None
        found.append(StemHints(stem=name, landmark=hints, style=style))
        reasons.append(reason)
    if all(reasons) and all(h.style is None for h in found):
        return StemsStage(status="unavailable", reason=reasons[0], seconds=time.time() - started)
    return StemsStage(
        status="done", stems=found, seconds=round(time.time() - started, 2),
        query_seconds=round(len(parts.vocals) / parts.rate, 2),
        model_revision=stems.revision(), reference_set="stems against full-mix references",
    )
