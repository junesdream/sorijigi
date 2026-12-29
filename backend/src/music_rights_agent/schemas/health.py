"""Response of GET /health."""

from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    audio_mode: Literal["off", "light", "full", "check"]  # what the audio upload does (AUDIO_MODE)
    # Whether the audio check sends excerpts of the audio to a recognition service (stage A2), so
    # the upload form can say so; without it only a fingerprint leaves the server.
    audio_excerpts_sent: bool = False
