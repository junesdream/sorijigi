"""Mapping of LangGraph stream chunks to SSE events (pure functions)."""

from types import SimpleNamespace

from music_rights_agent.api.events import done_event, error_event, map_chunk
from music_rights_agent.schemas.report import Finding, ReportStatus
from music_rights_agent.schemas.usage import NodeUsage


def finding() -> Finding:
    return Finding(check="spotify", verdict="unclear", reasoning="r", monetization="unclear",
                   monetization_note="n")


def test_task_start_becomes_node_started() -> None:
    chunk = {"id": "1", "name": "spotify", "input": {}, "triggers": []}

    assert map_chunk("tasks", chunk)[0].name == "node_started"
    assert map_chunk("tasks", chunk)[0].data == {"node": "spotify"}


def test_task_result_and_custom_chunks_are_not_shown() -> None:
    result = {"id": "1", "name": "spotify", "error": None, "interrupts": [], "result": {}}

    assert map_chunk("tasks", result) == []
    assert map_chunk("custom", {"anything": 1}) == []


def test_update_becomes_node_finished_with_usage() -> None:
    usage = [NodeUsage(node="spotify", tokens_in=2, tokens_out=3, cost_usd=0.01, duration_s=1)]
    event = map_chunk("updates", {"spotify": {"findings": [finding()], "usage": usage}})[0]

    assert event.name == "node_finished"
    assert event.data == {"node": "spotify", "verdict": "unclear", "monetization": "unclear",
                          "tokens_in": 2, "tokens_out": 3, "cost_usd": 0.01}


def test_cost_is_none_when_a_node_reported_no_cost() -> None:
    usage = [NodeUsage(node="x", tokens_in=1, tokens_out=1, cost_usd=None, duration_s=0)]
    event = map_chunk("updates", {"x": {"usage": usage}})[0]

    assert event.data["cost_usd"] is None and event.data["tokens_in"] == 1


def test_node_without_update_has_empty_fields() -> None:
    event = map_chunk("updates", {"license_check": None})[0]

    assert event.data["verdict"] is None and event.data["tokens_in"] is None


def test_interrupt_becomes_review_required_with_the_payload() -> None:
    payload = {"report": {"status": "draft"}, "error": None}
    chunk = {"__interrupt__": (SimpleNamespace(value=payload),)}

    events = map_chunk("updates", chunk)

    assert [e.name for e in events] == ["review_required"]
    assert events[0].data == payload


def test_done_and_error_events_are_short() -> None:
    assert done_event(ReportStatus.APPROVED).data == {"status": "approved"}
    event = error_event(RuntimeError("boom\nTraceback line 2"))
    assert event.name == "error" and event.data == {"message": "RuntimeError: boom"}
