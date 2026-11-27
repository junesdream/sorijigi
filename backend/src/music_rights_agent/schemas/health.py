"""Response of GET /health."""

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    audio_enabled: bool  # the audio similarity feature is on (AUDIO_ENABLED)
