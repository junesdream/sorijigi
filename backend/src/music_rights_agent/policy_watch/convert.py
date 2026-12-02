"""HTML to Markdown with markitdown (the library does the work; no custom parser)."""

import io
import threading
from functools import lru_cache

from markitdown import MarkItDown, StreamInfo

_lock = threading.Lock()  # one conversion at a time: the converter (magika) is not shared safely


class ConvertError(RuntimeError):
    """The page could not be converted to text."""


@lru_cache
def _converter() -> MarkItDown:
    return MarkItDown()


def html_to_markdown(body: bytes, charset: str | None = None) -> str:
    """The Markdown of an HTML page. Blocking: call it with asyncio.to_thread."""
    info = StreamInfo(extension=".html", mimetype="text/html", charset=charset)
    try:
        with _lock:
            result = _converter().convert_stream(io.BytesIO(body), stream_info=info)
    except Exception as exc:  # markitdown raises its own and library errors; one fixed text
        raise ConvertError("the page could not be converted to text") from exc
    return result.text_content
