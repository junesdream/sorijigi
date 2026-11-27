"""Error responses for the OpenAPI docs, so /docs does not show them as "Undocumented"."""

from typing import Any

from pydantic import BaseModel
from sse_starlette import EventSourceResponse

from music_rights_agent.schemas.events import RunStreamEvents


class ErrorDetail(BaseModel):
    detail: str


def _error(description: str) -> dict[str, Any]:
    return {"model": ErrorDetail, "description": description}


UNAUTHORIZED = {401: _error("Missing or wrong X-Access-Code header.")}
NOT_FOUND = {404: _error("Unknown run_id.")}
RATE_LIMITED = {429: _error("Too many runs from this IP, or the daily budget is used up.")}
# 422 from request validation keeps FastAPI's default schema; only the text is added.
UNPROCESSABLE_INPUT = {422: {"description": "The request body does not match the schema."}}
UNPROCESSABLE_REVIEW = {
    422: {"description": "Invalid body, or a decision that does not fit the report "
                         "(then `detail` says why and the run stays paused)."}
}
CONFLICT_REVIEW = {409: _error("The run is not waiting for a review, or it is busy.")}
CONFLICT_STREAM = {409: _error("The run is already streaming.")}


class EventStreamDoc(EventSourceResponse):
    """Only for the OpenAPI docs (route response_class): EventSourceResponse sets its media type
    per instance, so FastAPI would otherwise document the stream as application/json."""

    media_type = "text/event-stream"


def json_errors(*groups: dict[int, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Error responses for a route whose response_class is not JSON: FastAPI would put their
    model under that class's media type, so reference ErrorDetail as application/json instead
    (the model itself is registered by the other routes)."""
    ref = {"$ref": "#/components/schemas/ErrorDetail"}
    return {
        code: {"description": r["description"], "content": {"application/json": {"schema": ref}}}
        for group in groups
        for code, r in group.items()
    }


# The model lists the event names and their JSON data (schemas/events.py). The route uses
# response_class=EventStreamDoc, so FastAPI documents it as text/event-stream.
SSE_STREAM = {
    200: {
        "model": RunStreamEvents,
        "description": "Server-sent events. Each event's name is a field of the model, "
                       "its `data:` is the JSON of that field's type.",
    }
}
