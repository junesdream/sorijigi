"""Error responses for the OpenAPI docs, so /docs does not show them as "Undocumented"."""

from typing import Any

from pydantic import BaseModel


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
SSE_STREAM = {
    200: {
        "description": "Server-sent events: node_started, node_finished, review_required, "
                       "done, error.",
        "content": {"text/event-stream": {"schema": {"type": "string"}}},
    }
}
