"""Payloads of the server-sent events of GET /runs/{run_id}/stream (the JSON in `data:`).

The SSE `event:` name is the field name of RunStreamEvents below.
"""

from pydantic import BaseModel

from music_rights_agent.schemas.report import Monetization, Report, ReportStatus, Verdict


class NodeStarted(BaseModel):
    node: str


class NodeFinished(BaseModel):
    node: str
    # Findings and usage of the node; None for nodes that produce none (build_report, ...).
    verdict: Verdict | None = None
    monetization: Monetization | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None  # None = not reported (never estimated)
    duration_s: float | None = None


class ReviewRequired(BaseModel):
    report: Report  # the draft
    error: str | None = None  # why the last decision was rejected, if it was


class Done(BaseModel):
    status: ReportStatus


class ErrorEvent(BaseModel):
    message: str  # exception type and a fixed text; the details are only in the server log


class RunStreamEvents(BaseModel):
    """Documentation only: lists the event names and the data each one carries."""

    node_started: NodeStarted
    node_finished: NodeFinished
    review_required: ReviewRequired
    done: Done
    error: ErrorEvent
