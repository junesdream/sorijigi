"""API models for runs."""

from enum import StrEnum

from pydantic import BaseModel


class RunStatus(StrEnum):
    CREATED = "created"


class RunCreated(BaseModel):
    run_id: str
    status: RunStatus
