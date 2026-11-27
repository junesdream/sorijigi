"""Maps LangGraph stream chunks to SSE events. Pure functions, no I/O.

Event names: node_started, node_finished, review_required, done, error. Data is JSON-serializable.
"""

from typing import Any, NamedTuple

from music_rights_agent.schemas.report import ReportStatus


class Event(NamedTuple):
    name: str
    data: dict[str, Any]


def _node_finished(node: str, update: dict | None) -> Event:
    update = update or {}
    findings = update.get("findings") or []
    usage = update.get("usage") or []
    costs = [u.cost_usd for u in usage]
    return Event("node_finished", {
        "node": node,
        "verdict": findings[0].verdict.value if findings else None,
        "monetization": findings[0].monetization if findings else None,
        "tokens_in": sum(u.tokens_in for u in usage) if usage else None,
        "tokens_out": sum(u.tokens_out for u in usage) if usage else None,
        "cost_usd": sum(costs) if costs and None not in costs else None,
    })


def _from_updates(chunk: dict) -> list[Event]:
    events = []
    for node, update in chunk.items():
        if node == "__interrupt__":  # a tuple of Interrupt objects; the payload is the draft
            events.extend(Event("review_required", i.value) for i in update[:1])
        else:
            events.append(_node_finished(node, update))
    return events


def map_chunk(mode: str, chunk: Any) -> list[Event]:
    """Events for one (mode, chunk) pair of graph.astream; [] for chunks that are not shown."""
    if mode == "tasks" and "input" in chunk:  # task start (a task result has no "input")
        return [Event("node_started", {"node": chunk["name"]})]
    if mode == "updates":
        return _from_updates(chunk)
    return []


def review_required_event(payload: dict) -> Event:
    return Event("review_required", payload)


def done_event(status: ReportStatus) -> Event:
    return Event("done", {"status": status.value})


def error_event(exc: BaseException) -> Event:
    """Short message only: exception type and the first line, never a stack trace."""
    first_line = (str(exc).splitlines() or [""])[0][:200]
    return Event("error", {"message": f"{type(exc).__name__}: {first_line}".rstrip(": ")})
