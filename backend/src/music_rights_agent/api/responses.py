"""Error responses for the OpenAPI docs, so /docs does not show them as "Undocumented"."""

from typing import Any, Literal

from pydantic import BaseModel
from sse_starlette import EventSourceResponse

from music_rights_agent.schemas.catalog import CatalogRejected
from music_rights_agent.schemas.events import RunStreamEvents


class ErrorDetail(BaseModel):
    detail: str


def _error(description: str) -> dict[str, Any]:
    return {"model": ErrorDetail, "description": description}


UNAUTHORIZED = {401: _error("Not signed in: no session cookie, or it expired (POST /auth/login).")}
NOT_FOUND = {404: _error("Unknown run_id, or a run of another user.")}
RATE_LIMITED = {
    429: _error("Too many requests from this user, or the user's or the service's daily budget "
                "is used up.")
}
RATE_LIMITED_STREAM = {
    429: _error(
        "Too many requests from this user, or, for a run that has not started, the user's or the "
        "service's daily budget or the run's catalog budget is used up."
    )
}
# Documented on every route (router level): the per-IP limit counts before the login is checked.
RATE_LIMITED_API = {429: _error("Too many requests from this IP.")}
# A request that changes something from a page of an origin outside CORS_ORIGINS (the session
# cookie is only used for the app's own pages); documented on every route.
FORBIDDEN_ORIGIN = {403: _error("The request comes from an origin that is not in CORS_ORIGINS.")}


# POST /auth/register, /auth/login
FORBIDDEN_SIGNUP = {
    403: _error("There is no login (AUTH_DISABLED), so no sign-up (`SIGNUP_DISABLED`).")
}
ALREADY_REGISTERED = {
    400: _error("An account with this address exists (`REGISTER_USER_ALREADY_EXISTS`).")
}
RATE_LIMITED_AUTH = {429: _error("Too many sign-ups or logins from this IP.")}
# 422 from request validation keeps FastAPI's default schema; only the text is added.
UNPROCESSABLE_INPUT = {422: {"description": "The request body does not match the schema."}}
UNPROCESSABLE_REVIEW = {
    422: {"description": "Invalid body, or a decision that does not fit the report "
                         "(then `detail` says why and the run stays paused)."}
}
CONFLICT_REVIEW = {409: _error("The run is not waiting for a review, or it is busy.")}
CONFLICT_STREAM = {409: _error("The run is already streaming.")}


# POST /runs/{run_id}/upload-pack
CONFLICT_PACK = {
    409: _error(
        "The run is not done, its report was rejected (no pack without a human approval), or the "
        "pack is being generated."
    )
}
RATE_LIMITED_PACK = {
    429: _error("Too many requests from this IP, or a daily budget is used up.")
}
BAD_GATEWAY_PACK = {
    502: _error("The model call failed or timed out. Nothing was stored; try again.")
}


# /policy-checks routes
CONFLICT_POLICY_CHECK = {409: _error("A policy check is already running.")}
RATE_LIMITED_POLICY_CHECK = {
    429: _error("Too many requests from this user, or the daily budget is used up.")
}
NOT_FOUND_POLICY_CHECK = {404: _error("No policy check has been run yet.")}
UNKNOWN_POLICY_CHECK = {404: _error("Unknown check_id.")}
CONFLICT_POLICY_REVIEW = {
    409: _error("The check is not finished (still running, or it failed), or a change in the "
                "request was already reviewed (nothing was applied).")
}
UNPROCESSABLE_POLICY_REVIEW = {
    422: {"description": "Invalid body, or a file that is not a relevant change of this check "
                         "(then `detail` says which; nothing was applied)."}
}


# POST /catalogs and GET /catalogs/{catalog_id}
CATALOG_NOT_FOUND = {404: _error("Unknown catalog_id, or a catalog of another user.")}
CATALOG_TOO_LARGE = {
    413: {"model": CatalogRejected, "description": "The CSV is larger than 128 KiB."}
}
CATALOG_REJECTED = {
    422: {
        "model": CatalogRejected,
        "description": "Not a multipart upload with a `file` field, or the CSV is not valid "
        "(unknown or missing column, more than 20 rows, an invalid row). `errors` lists every "
        "problem by row; nothing was created.",
    }
}


class AudioError(ErrorDetail):
    """Error body of the audio upload: `detail` for people, `code` for programs."""

    code: Literal[
        "too_large", "unsupported_format", "too_short", "too_long", "unreadable",
        "audio_busy", "audio_unavailable",
    ]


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


# POST /runs/{run_id}/audio
AUDIO_NOT_FOUND = {
    404: _error("Unknown run, or AUDIO_MODE is not `full` (detail `audio_disabled`).")
}
AUDIO_CONFLICT = {
    409: _error(
        "The run is finished (done or error), already has an audio analysis (detail "
        "`audio_already_analysed`), or an upload for it is being analysed."
    )
}
AUDIO_TOO_LARGE = {
    413: {"model": AudioError, "description": "The upload is larger than AUDIO_MAX_BYTES."}
}
AUDIO_UNSUPPORTED = {
    415: {"model": AudioError, "description": "Not a WAV, FLAC or MP3 file (read from the header)."}
}
AUDIO_UNPROCESSABLE = {
    422: {
        "model": AudioError,
        "description": "Too short, too long, unreadable, or not a multipart upload with a `file` "
        "field. `code` is too_short, too_long or unreadable.",
    }
}

# POST /runs/{run_id}/audio-info (AUDIO_MODE=light); 413 and 415 are the ones above
AUDIO_INFO_NOT_FOUND = {
    404: _error("Unknown run, or AUDIO_MODE is not `light` (detail `audio_disabled`).")
}
AUDIO_INFO_CONFLICT = {
    409: _error(
        "The run is finished (done or error) or already has an audio file (detail "
        "`audio_already_analysed`)."
    )
}
AUDIO_INFO_UNPROCESSABLE = {
    422: {
        "model": AudioError,
        "description": "Damaged, cut off or without audio, or not a multipart upload with a "
        "`file` field. `code` is `unreadable`.",
    }
}
AUDIO_UNAVAILABLE = {
    503: {
        "model": AudioError,
        "description": "`audio_busy`: another track is being analysed (nothing is queued; retry "
        "after the `Retry-After` seconds). `audio_unavailable`: audio is on, but the audio "
        "packages are not installed.",
        "headers": {
            "Retry-After": {
                "description": "Seconds to wait before retrying (with `audio_busy`).",
                "schema": {"type": "integer"},
            }
        },
    }
}


# POST /runs/{run_id}/audio-jobs and GET /runs/{run_id}/audio-jobs/{job_id} (AUDIO_MODE=check);
# 413, 415 and 422 are the audio upload errors above
AUDIO_JOB_NOT_FOUND = {
    404: _error(
        "Unknown run or job, or AUDIO_MODE is not `check` (detail `audio_disabled`)."
    )
}
AUDIO_JOB_CONFLICT = {
    409: _error(
        "The run is finished (done or error), or it already has an audio check that is not "
        "failed (detail `audio_already_analysed`)."
    )
}
