"""API models for runs."""

from enum import StrEnum

from pydantic import BaseModel


class RunStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    REVIEW_REQUIRED = "review_required"
    DONE = "done"
    ERROR = "error"
    INTERRUPTED = "interrupted"  # stream closed by the client mid-run; resumable


class RunCreated(BaseModel):
    run_id: str
    status: RunStatus
