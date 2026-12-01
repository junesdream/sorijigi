"""Maps LangGraph stream chunks to SSE events. Pure functions, no I/O.

Event names: node_started, node_finished, review_required, done, error. Data: schemas/events.py.
"""

from typing import Any, NamedTuple

from pydantic import BaseModel

from music_rights_agent.schemas.events import (
    Done,
    ErrorEvent,
    NodeFinished,
    NodeStarted,
    ReviewRequired,
)
from music_rights_agent.schemas.report import ReportStatus

RUN_FAILED_NOTE = "The run could not be completed."


class Event(NamedTuple):
    name: str  # the SSE event name
    data: BaseModel  # its JSON payload (schemas/events.py)


def _node_finished(node: str, update: dict | None) -> Event:
    update = update or {}
    findings = update.get("findings") or []
    usage = update.get("usage") or []
    costs = [u.cost_usd for u in usage]
    return Event("node_finished", NodeFinished(
        node=node,
        verdict=findings[0].verdict if findings else None,
        monetization=findings[0].monetization if findings else None,
        tokens_in=sum(u.tokens_in for u in usage) if usage else None,
        tokens_out=sum(u.tokens_out for u in usage) if usage else None,
        cost_usd=sum(costs) if costs and None not in costs else None,
        duration_s=round(sum(u.duration_s for u in usage), 3) if usage else None,
    ))


def _from_updates(chunk: dict) -> list[Event]:
    events = []
    for node, update in chunk.items():
        if node == "__interrupt__":  # a tuple of Interrupt objects; the payload is the draft
            events.extend(review_required_event(i.value) for i in update[:1])
        else:
            events.append(_node_finished(node, update))
    return events


def map_chunk(mode: str, chunk: Any) -> list[Event]:
    """Events for one (mode, chunk) pair of graph.astream; [] for chunks that are not shown."""
    if mode == "tasks" and "input" in chunk:  # task start (a task result has no "input")
        return [Event("node_started", NodeStarted(node=chunk["name"]))]
    if mode == "updates":
        return _from_updates(chunk)
    return []


def review_required_event(payload: dict) -> Event:
    """payload: what human_review passes to interrupt(): {"report": ..., "error": ...}."""
    return Event("review_required", ReviewRequired.model_validate(payload))


def done_event(status: ReportStatus) -> Event:
    return Event("done", Done(status=status))


def error_event(exc: BaseException) -> Event:
    """The exception type and a fixed text. The exception text (provider messages, request
    details) and the stack trace never go to the client; the caller logs them."""
    return Event("error", ErrorEvent(message=f"{type(exc).__name__}: {RUN_FAILED_NOTE}"))
