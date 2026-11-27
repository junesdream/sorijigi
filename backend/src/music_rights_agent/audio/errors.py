"""Upload validation errors. No imports from the audio extra: the API can catch them without
soundfile, torch or scipy being installed."""

from typing import Literal

ErrorCode = Literal["too_large", "unsupported_format", "too_short", "too_long", "unreadable"]


class AudioValidationError(Exception):
    """The upload cannot be used. `code` is stable (for the API), `message` is for people."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
