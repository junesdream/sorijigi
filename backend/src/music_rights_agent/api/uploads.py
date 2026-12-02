"""Reading a multipart upload with a hard size cap (audio and catalog uploads share it).

The cap has to be applied while reading the request: FastAPI would parse an `UploadFile`
parameter (and spool it to disk) BEFORE the route runs, so routes read the body here instead.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

MULTIPART_OVERHEAD = 1024 * 1024  # boundaries and headers around the file in the request body


async def _chunks(body: bytes) -> AsyncIterator[bytes]:
    yield body


async def read_body(request: Request, limit: int) -> bytes | None:
    """The request body, or None as soon as it exceeds `limit` bytes."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return None  # rejected early, nothing is read
    parts, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            return None
        parts.append(chunk)
    return b"".join(parts)


async def read_file_field(request: Request, body: bytes, max_bytes: int) -> bytes | None:
    """At most `max_bytes` + 1 bytes of the `file` field, or None if the body is not a
    multipart upload with exactly that field."""
    try:
        form = await MultiPartParser(
            request.headers, _chunks(body), max_files=1, max_fields=1
        ).parse()
    except (MultiPartException, AssertionError, KeyError):
        return None
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            return None
        return await upload.read(max_bytes + 1)
    finally:
        await form.close()  # closes the spooled upload file(s)
