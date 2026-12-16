"""API models for runs."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from music_rights_agent.schemas.audio import AudioFileInfo, AudioSimilarity
from music_rights_agent.schemas.audio_check import AudioJob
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


class RecheckReason(BaseModel):
    """Why a finished run needs a recheck: a person accepted a relevant change of a policy
    snapshot that the run's report cites (see docs/design/policy_watch.md)."""

    file: str  # policy file name of the snapshot
    source: str | None = None
    title: str | None = None
    check_id: str  # the policy check in which the change was accepted
    summary: str  # what changed, as the model wrote it
    marked_at: datetime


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
    audio: AudioSimilarity | None = None  # style hint for an uploaded track (AUDIO_MODE=full)
    audio_file: AudioFileInfo | None = None  # what was read from the upload (AUDIO_MODE=light)
    audio_check: AudioJob | None = None  # the audio check job of the run (AUDIO_MODE=check)
    # A policy the report cites changed after the report was made (accepted by a person). The
    # report is not changed: start a new run to check the track against the current policy.
    needs_recheck: bool = False
    recheck_reasons: list[RecheckReason] = Field(default_factory=list)


class RunSummary(BaseModel):
    """One line of the run history: who and what, how far, and the verdict per check."""

    run_id: str
    title: str
    artist: str
    status: RunStatus
    # The report's checks once there is a report (they carry the reviewer's changes), otherwise
    # the checks finished so far: one entry for the license and one per target platform.
    verdicts: list[FindingSummary] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    cost_complete: bool = True  # False: the total is a lower bound
    needs_recheck: bool = False  # a cited policy changed after the report (see RunView)
    catalog_id: str | None = None  # set when the run belongs to an uploaded catalog
    created_at: datetime


class RunList(BaseModel):
    """A page of the run history, newest first. `total` counts all runs that match the filter."""

    runs: list[RunSummary]
    total: int
    limit: int
    offset: int
