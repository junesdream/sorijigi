"""Which AudioWorker the app uses (AUDIO_WORKER): the choice, and the checks of its settings.

`local` returns None: the job router then makes its `LocalWorker` on the first upload, because
that imports the audio extra and the app must start without it. `modal` returns a `ModalWorker`
and fails at start when its settings are incomplete, so a wrong deploy shows at once and not at
the first upload.
"""

from typing import cast, get_args

from music_rights_agent.audio.stages import recognition_on
from music_rights_agent.audio.worker import AudioWorker
from music_rights_agent.config import Settings
from music_rights_agent.schemas.audio_check import StageId

# Every stage the schema knows (D, cover, came after the first version of this list), so a new
# stage can be deployed on the Server without a second list to keep in step.
STAGE_IDS: tuple[StageId, ...] = get_args(StageId)


def parse_stages(text: str) -> list[StageId]:
    """`"B,G,C"` -> ["B", "G", "C"]. Unknown or repeated ids are a mistake, not ignored."""
    ids = [part.strip().upper() for part in text.split(",") if part.strip()]
    unknown = [i for i in ids if i not in STAGE_IDS]
    if unknown or len(ids) != len(set(ids)) or not ids:
        raise ValueError(
            f"MODAL_AUDIO_STAGES must list each of {', '.join(STAGE_IDS)} at most once, "
            f"for example B,G (got {text!r})"
        )
    return cast(list[StageId], ids)


def sends_excerpts(settings: Settings) -> bool:
    """Whether the audio check runs stage A2, the only one that sends audio (excerpts) to another
    service: on Modal when the Server is deployed with it (MODAL_AUDIO_STAGES; its token lives
    there), locally when this server has it switched on."""
    if settings.audio_mode != "check":
        return False
    if settings.audio_worker == "modal":
        return "A2" in parse_stages(settings.modal_audio_stages)
    return recognition_on(settings)


def remote_worker(settings: Settings) -> AudioWorker | None:
    """The worker chosen by AUDIO_WORKER, or None for the default (local, made on first use)."""
    if settings.audio_worker == "local":
        return None
    from music_rights_agent.audio.modal_worker import ModalWorker

    url = settings.modal_audio_url.strip()
    token = settings.modal_audio_token.get_secret_value().strip()
    if not url.startswith("https://"):  # the token and the audio must not travel in the clear
        raise ValueError("AUDIO_WORKER=modal needs MODAL_AUDIO_URL, an https:// address")
    if not token:
        raise ValueError("AUDIO_WORKER=modal needs MODAL_AUDIO_TOKEN (a Modal proxy auth token)")
    return ModalWorker(
        url, token, parse_stages(settings.modal_audio_stages),
        cold_start_s=settings.modal_cold_start_s,
    )
