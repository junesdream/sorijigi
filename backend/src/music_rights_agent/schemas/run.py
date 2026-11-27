"""API models for runs."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from music_rights_agent.schemas.audio import AudioSimilarity
from music_rights_agent.schemas.report import Check, Monetization, Report, Verdict
from music_rights_agent.schemas.track import TrackInput
from music_rights_agent.schemas.usage import NodeUsage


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


class FindingSummary(BaseModel):
    """Verdict of one finished check, available while the run is still going."""

    check: Check
    verdict: Verdict
    monetization: Monetization


class RunView(BaseModel):
    """Current state of one run: the runs table row plus what the checkpoint says."""

    run_id: str
    status: RunStatus
    created_at: datetime
    input: TrackInput
    # Draft while paused at the review, final when done, None before the first step is done.
    report: Report | None = None
    next: list[str] = Field(default_factory=list)  # node(s) still to run (empty when done)
    findings: list[FindingSummary] = Field(default_factory=list)  # finished checks so far
    usage: list[NodeUsage] = Field(default_factory=list)
    total_cost_usd: float = 0.0  # sum of the costs reported so far
    cost_complete: bool = True  # False when a node reported no cost (total is a lower bound)
    review_error: str | None = None  # why the last review decision was rejected, if it was
    audio: AudioSimilarity | None = None  # style hint for an uploaded track, if there was one
