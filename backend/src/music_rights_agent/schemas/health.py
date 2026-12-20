"""Response of GET /health."""

from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: str
    audio_mode: Literal["off", "light", "full", "check"]  # what the audio upload does (AUDIO_MODE)
