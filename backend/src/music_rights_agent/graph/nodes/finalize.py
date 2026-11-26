"""finalize node: applies the human review to the draft report (status, overrides, timestamp)."""

from datetime import UTC, datetime

from music_rights_agent.graph.state import GraphState
from music_rights_agent.schemas.report import CheckResult, ReportStatus
from music_rights_agent.schemas.review import ReviewAction, VerdictOverride

STATUS_BY_ACTION = {
    ReviewAction.APPROVE: ReportStatus.APPROVED,
    ReviewAction.EDIT: ReportStatus.EDITED,
    ReviewAction.REJECT: ReportStatus.REJECTED,
}


def _apply(result: CheckResult, override: VerdictOverride | None) -> CheckResult:
    if override is None:
        return result
    return result.model_copy(
        update={
            "original_verdict": result.verdict,  # the LLM verdict stays visible
            "verdict": override.verdict,
            "overridden_by_human": True,
            "reviewer_note": override.note,
        }
    )


def finalize(state: GraphState) -> dict:
    report = state["report"]
    decision = state["review"]
    overrides = {o.platform: o for o in decision.overrides}
    final = report.model_copy(
        update={
            "checks": [_apply(r, overrides.get(r.check)) for r in report.checks],
            "status": STATUS_BY_ACTION[decision.action],
            "reviewer_comment": decision.comment,
            "reviewed_at": datetime.now(UTC),
        }
    )
    return {"report": final}
