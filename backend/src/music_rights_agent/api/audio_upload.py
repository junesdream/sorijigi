"""What the two audio upload routes share (audio.py: full mode, audio_info.py: light mode)."""

from fastapi import Request
from fastapi.responses import JSONResponse

from music_rights_agent.api.uploads import MULTIPART_OVERHEAD, read_body, read_file_field
from music_rights_agent.config import Settings
from music_rights_agent.schemas.run import RunStatus

HTTP_STATUS = {"too_large": 413, "unsupported_format": 415}  # everything else: 422
FINISHED = {RunStatus.DONE.value, RunStatus.ERROR.value}
MULTIPART_BODY = {"multipart/form-data": {"schema": {
    "type": "object",
    "properties": {"file": {"type": "string", "format": "binary"}},
    "required": ["file"],
}}}


def audio_error(code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"detail": message, "code": code}, status_code=HTTP_STATUS.get(code, 422)
    )


async def read_audio_file(request: Request, settings: Settings) -> bytes | JSONResponse:
    """At most AUDIO_MAX_BYTES + 1 bytes of the `file` field, or the error response."""
    body = await read_body(request, settings.audio_max_bytes + MULTIPART_OVERHEAD)
    if body is None:
        return audio_error(
            "too_large", f"The upload is larger than {settings.audio_max_bytes} bytes."
        )
    data = await read_file_field(request, body, settings.audio_max_bytes)
    if data is None:
        return audio_error(
            "unreadable", "Expected a multipart/form-data upload with a `file` field."
        )
    return data
