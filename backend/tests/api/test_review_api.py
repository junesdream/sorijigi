"""POST /runs/{id}/review and GET /runs/{id} with the fake checks (no LLM calls)."""

import pytest
from conftest import VALID

from music_rights_agent.storage.runs import get_run


def paused_run(client) -> str:
    """A run streamed up to the human review pause."""
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")
    return run_id


def review(client, run_id, body):
    return client.post(f"/runs/{run_id}/review", json=body)


def stored_status(client, run_id) -> str:
    return client.portal.call(get_run, client.app.state.db, run_id)["status"]


def test_approve_returns_the_final_report_and_marks_the_run_done(client) -> None:
    run_id = paused_run(client)

    response = review(client, run_id, {"action": "approve", "comment": "ok"})

    assert response.status_code == 200
    report = response.json()
    assert report["status"] == "approved"
    assert report["reviewer_comment"] == "ok"
    assert report["reviewed_at"] is not None
    assert stored_status(client, run_id) == "done"
    assert client.app.state.active_runs == set()


def test_override_keeps_the_original_verdict(client) -> None:
    run_id = paused_run(client)
    body = {"action": "edit", "comment": "my reason",
            "overrides": [{"platform": "spotify", "verdict": "not_allowed", "note": "n"}]}

    report = review(client, run_id, body).json()

    spotify = next(c for c in report["checks"] if c["check"] == "spotify")
    assert report["status"] == "edited"
    assert report["reviewer_comment"] == "my reason"
    assert spotify["verdict"] == "not_allowed"
    assert spotify["original_verdict"] == "unclear"
    assert spotify["overridden_by_human"] is True
    assert spotify["reviewer_note"] == "n"


def test_invalid_decision_is_422_and_the_run_stays_paused(client) -> None:
    run_id = paused_run(client)
    body = {"action": "edit", "comment": "c",
            "overrides": [{"platform": "soundcloud", "verdict": "allowed", "note": "n"}]}

    response = review(client, run_id, body)  # soundcloud was not checked in this run

    assert response.status_code == 422
    assert "not in the report" in response.json()["detail"]
    assert stored_status(client, run_id) == "review_required"
    view = client.get(f"/runs/{run_id}").json()
    assert view["review_error"] is not None and view["report"]["status"] == "draft"
    assert client.app.state.active_runs == set()
    assert review(client, run_id, {"action": "approve"}).status_code == 200  # still resumable


def test_review_on_a_run_that_was_not_started_is_409(client) -> None:
    run_id = client.post("/runs", json=VALID).json()["run_id"]

    assert review(client, run_id, {"action": "approve"}).status_code == 409


def test_second_review_of_a_finished_run_is_409(client) -> None:
    run_id = paused_run(client)
    review(client, run_id, {"action": "approve"})

    second = review(client, run_id, {"action": "reject", "comment": "too late"})  # valid reject

    assert second.status_code == 409


def test_review_while_the_run_is_busy_is_409(client) -> None:
    run_id = paused_run(client)
    client.app.state.active_runs.add(run_id)  # a stream or another review is running

    assert review(client, run_id, {"action": "approve"}).status_code == 409
    assert client.app.state.active_runs == {run_id}  # the other owner keeps its claim


def test_review_of_an_unknown_run_is_404(client) -> None:
    assert review(client, "nope", {"action": "approve"}).status_code == 404


def test_malformed_decision_is_422(client) -> None:
    run_id = paused_run(client)

    assert review(client, run_id, {"action": "edit"}).status_code == 422  # edit needs overrides
    assert stored_status(client, run_id) == "review_required"


def test_override_needs_a_reason(client) -> None:
    run_id = paused_run(client)
    override = {"platform": "spotify", "verdict": "not_allowed"}

    edit = {"action": "edit", "comment": "c"}
    missing = review(client, run_id, {**edit, "overrides": [override]})
    blank = review(client, run_id, {**edit, "overrides": [{**override, "note": "  "}]})

    assert missing.status_code == 422 and blank.status_code == 422
    assert stored_status(client, run_id) == "review_required"


def test_override_needs_a_comment_like_reject(client) -> None:
    run_id = paused_run(client)
    override = {"platform": "spotify", "verdict": "not_allowed", "note": "n"}

    missing = review(client, run_id, {"action": "edit", "overrides": [override]})
    blank = review(client, run_id, {"action": "edit", "comment": "  ", "overrides": [override]})

    assert missing.status_code == 422 and blank.status_code == 422
    assert "needs a reason in the comment" in missing.text
    assert stored_status(client, run_id) == "review_required"


def test_reject_needs_a_reason(client) -> None:
    run_id = paused_run(client)

    assert review(client, run_id, {"action": "reject"}).status_code == 422
    assert review(client, run_id, {"action": "reject", "comment": "  "}).status_code == 422
    assert stored_status(client, run_id) == "review_required"


def test_reject_with_a_reason_finishes_the_run_with_a_rejected_report(client) -> None:
    run_id = paused_run(client)

    response = review(client, run_id, {"action": "reject", "comment": " sources outdated "})

    assert response.status_code == 200
    report = response.json()
    assert report["status"] == "rejected" and report["reviewer_comment"] == "sources outdated"
    assert not any(c["overridden_by_human"] for c in report["checks"])  # verdicts untouched
    assert stored_status(client, run_id) == "done"  # same run status as an approval


def test_get_unknown_run_is_404(client) -> None:
    assert client.get("/runs/nope").status_code == 404


def test_get_created_run(client) -> None:
    run_id = client.post("/runs", json=VALID).json()["run_id"]

    view = client.get(f"/runs/{run_id}").json()

    assert view["status"] == "created"
    assert view["input"]["title"] == "Song"
    assert view["report"] is None and view["next"] == [] and view["usage"] == []
    assert view["total_cost_usd"] == 0 and view["review_error"] is None


def test_get_paused_run(client) -> None:
    view = client.get(f"/runs/{paused_run(client)}").json()

    assert view["status"] == "review_required"
    assert view["report"]["status"] == "draft"
    assert view["next"] == ["human_review"]
    assert [u["node"] for u in view["usage"]] == ["license_check", "youtube_channel", "spotify"]
    assert view["total_cost_usd"] == pytest.approx(0.03)
    assert view["cost_complete"] is True and view["review_error"] is None
    assert [(f["check"], f["verdict"]) for f in view["findings"]] == [
        ("license", "unclear"), ("youtube_channel", "unclear"), ("spotify", "unclear"),
    ]


def test_get_done_run(client) -> None:
    run_id = paused_run(client)
    review(client, run_id, {"action": "approve"})

    view = client.get(f"/runs/{run_id}").json()

    assert view["status"] == "done"
    assert view["report"]["status"] == "approved"
    assert view["next"] == []
