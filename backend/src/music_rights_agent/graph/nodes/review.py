"""human_review node: pauses the graph with the draft report and validates the reviewer's answer.

The node re-runs from the top on every resume, so nothing before interrupt() may have side
effects or call an LLM. An invalid answer does not raise: raising would leave the bad resume
value stored on the thread and make it impossible to resume. Instead the node pauses again
with the same draft and an `error` message, until a valid ReviewDecision arrives.
"""

from typing import Any

from langgraph.types import interrupt
from pydantic import ValidationError

from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.report import Report
from music_rights_agent.schemas.review import FAILED_CHECKS, ReviewDecision


def failed_checks(report: Report) -> list[str]:
    """The checks that were stopped, failed or not run: their verdicts are placeholders."""
    return [str(result.check) for result in report.checks if result.error]


def parse_decision(value: Any, report: Report) -> ReviewDecision:
    """Validate a resume value against ReviewDecision and the report. Raises ValueError."""
    try:
        decision = ReviewDecision.model_validate(
            value, context={FAILED_CHECKS: failed_checks(report)}
        )
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in err['loc']) or 'value'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ValueError(f"invalid review decision: {details}") from exc
    in_report = {result.check for result in report.checks}
    missing = [o.platform.value for o in decision.overrides if o.platform not in in_report]
    if missing:
        raise ValueError(
            f"invalid review decision: overrides for checks not in the report: {missing}"
        )
    return decision


def review_payload(report: Report, error: str | None) -> dict:
    return {"report": report.model_dump(mode="json"), "error": error}


def human_review(state: GraphState) -> dict:
    report = state["report"]
    error: str | None = None
    while True:
        value = interrupt(review_payload(report, error))
        try:
            return {"review": parse_decision(value, report)}
        except ValueError as exc:
            error = str(exc)
