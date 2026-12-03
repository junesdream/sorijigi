"""Stopped or failed checks in the report, and what the review requires for them. No API calls."""

import pytest
from pydantic import ValidationError

from music_rights_agent.graph.nodes import report as report_node
from music_rights_agent.graph.nodes.review import failed_checks, parse_decision
from music_rights_agent.schemas.report import CHECK_ERROR_MAX_LENGTH, CheckResult, Finding, Report
from music_rights_agent.schemas.review import FAILED_CHECKS, ReviewDecision
from music_rights_agent.schemas.track import TrackInput

TRACK = TrackInput(
    title="Song", artist="Artist", ai_tool="suno", target_platforms=["spotify", "deezer"],
    monetize=True,
)
STOPPED = "Check stopped: timed out after 90 s."


def finding(check: str) -> Finding:
    return Finding(check=check, verdict="unclear", reasoning="r", monetization="unclear",
                   monetization_note="n")


def result(check: str, error: str | None = None) -> CheckResult:
    return CheckResult(check=check, verdict="unclear", monetization="unclear",
                       monetization_note="n", intended_monetization=True, reasoning="r",
                       error=error)


def test_a_check_error_longer_than_the_limit_is_refused() -> None:
    assert result("spotify", "x" * CHECK_ERROR_MAX_LENGTH).error is not None
    with pytest.raises(ValidationError):
        result("spotify", "x" * (CHECK_ERROR_MAX_LENGTH + 1))


def report(*failed: str) -> Report:
    checks = [result(name, STOPPED if name in failed else None)
              for name in ("license", "spotify", "deezer")]
    return Report(track=TRACK, checks=checks)


# --- the report knows which checks did not finish ------------------------------------------


@pytest.fixture
def build(monkeypatch):
    monkeypatch.setattr(report_node, "get_chunk_metadata", lambda ids: {})

    def run(findings, errors):
        state = {"track": TRACK, "findings": findings, "errors": errors, "usage": []}
        return {r.check: r for r in report_node.build_report(state)["report"].checks}

    return run


def test_the_error_of_a_stopped_check_is_on_its_check_result(build) -> None:
    checks = build([finding("license"), finding("spotify"), finding("deezer")],
                   [f"spotify: {STOPPED}"])
    assert checks["spotify"].error == STOPPED
    assert checks["license"].error is None and checks["deezer"].error is None


def test_a_check_that_was_not_run_for_the_budget_has_an_error_too(build) -> None:
    checks = build([finding("license"), finding("spotify")], [])  # deezer was skipped
    assert checks["deezer"].error == report_node.NOT_CHECKED_NOTE
    assert checks["spotify"].error is None


def test_an_error_of_no_check_is_ignored_and_the_first_error_of_a_check_wins(build) -> None:
    checks = build([finding("license"), finding("spotify"), finding("deezer")],
                   ["something else: boom", f"deezer: {STOPPED}", "deezer: second"])
    assert [c.error for c in checks.values()] == [None, None, STOPPED]


def test_failed_checks_lists_the_checks_with_an_error() -> None:
    assert failed_checks(report("license", "deezer")) == ["license", "deezer"]
    assert failed_checks(report()) == []


# --- the decision ---------------------------------------------------------------------------


def decide(body: dict, *failed: str) -> ReviewDecision:
    return ReviewDecision.model_validate(body, context={FAILED_CHECKS: list(failed)})


def override(platform: str) -> dict:
    return {"platform": platform, "verdict": "allowed", "note": "checked by hand"}


def test_approving_with_a_failed_check_needs_a_comment() -> None:
    with pytest.raises(ValidationError, match=r"stopped or failed checks \(spotify\)"):
        decide({"action": "approve"}, "spotify")
    with pytest.raises(ValidationError, match="needs a reason"):
        decide({"action": "approve", "comment": "   "}, "spotify")
    assert decide({"action": "approve", "comment": "Provider outage."}, "spotify").comment


def test_without_a_failed_check_approving_needs_no_comment() -> None:
    assert decide({"action": "approve"}).action == "approve"


def test_without_context_the_decision_validates_as_before() -> None:
    assert ReviewDecision.model_validate({"action": "approve"}).comment is None  # API body


def test_an_override_of_the_failed_check_is_its_own_reason() -> None:
    body = {"action": "edit", "overrides": [override("spotify")]}
    assert decide({**body, "comment": "Overridden by hand."}, "spotify").action == "edit"


def test_an_edit_still_needs_its_comment_when_it_overrides_the_failed_check() -> None:
    body = {"action": "edit", "overrides": [override("spotify")]}
    with pytest.raises(ValidationError, match="edit.*needs a reason in the comment"):
        decide(body, "spotify")


def test_overriding_another_platform_does_not_excuse_the_failed_check() -> None:
    body = {"action": "edit", "overrides": [override("deezer")]}
    with pytest.raises(ValidationError, match=r"\(spotify\)"):
        decide(body, "spotify")
    assert decide({**body, "comment": "Spotify check failed, see logs."}, "spotify")


def test_the_license_check_cannot_be_overridden_so_it_always_needs_the_comment() -> None:
    body = {"action": "edit", "overrides": [override("spotify")]}
    with pytest.raises(ValidationError, match=r"\(license\)"):
        decide(body, "license", "spotify")


def test_rejecting_keeps_its_own_rule_and_is_not_blocked_by_failed_checks() -> None:
    assert decide({"action": "reject", "comment": "Not usable."}, "spotify").action == "reject"
    with pytest.raises(ValidationError, match="reject"):
        decide({"action": "reject"}, "spotify")


def test_parse_decision_uses_the_failed_checks_of_the_report() -> None:
    with pytest.raises(ValueError, match=r"stopped or failed checks \(spotify\)"):
        parse_decision({"action": "approve"}, report("spotify"))
    assert parse_decision({"action": "approve", "comment": "ok"}, report("spotify")).comment == "ok"
    assert parse_decision({"action": "approve"}, report()).action == "approve"
