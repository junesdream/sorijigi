"""POST /policy-checks (background task) and its polling: storage, guards, budget, no network.

The fixtures (fake web, fake model, `gate`) are in conftest.py; the review is in
test_policy_review.py.
"""

from datetime import UTC, datetime

import pytest
from policy_check_helpers import run_check, settle, wait_for

from music_rights_agent.api import policy_check_run as service
from music_rights_agent.schemas.policy_watch import PolicyCheck
from music_rights_agent.storage.policy_checks import (
    INTERRUPTED,
    fail_interrupted_checks,
    insert_policy_check,
)


def test_the_post_answers_202_with_a_running_check_that_ends_as_done(watcher, assessed) -> None:
    client = watcher()

    response = client.post("/policy-checks")

    assert response.status_code == 202
    started = response.json()
    assert started["status"] == "running" and len(started["check_id"]) == 32
    assert started["summary"] is None and started["finished_at"] is None
    assert started["snapshots"] == [] and started["disclaimer"] == "Not legal advice."
    body = wait_for(client, started["check_id"])
    assert body["status"] == "done" and body["check_id"] == started["check_id"]
    assert body["summary"] == {
        "total": 5, "unchanged": 1, "changed": 1, "relevant": 1, "not_comparable": 1, "errors": 2,
    }
    assert body["finished_at"] is not None and body["cost_usd"] == pytest.approx(0.02)
    changed = next(s for s in body["snapshots"] if s["status"] == "changed")
    assert changed["file"] == "b_changed.md" and changed["assessment"]["topics"] == ["monetization"]
    assert changed["review"] is None
    assert assessed == ["b_changed.md"]


def test_a_running_check_can_be_polled_and_blocks_a_second_one(watcher, gate) -> None:
    client = watcher()
    gate.clear()  # the model call waits, so the check stays running

    started = client.post("/policy-checks").json()
    polled = client.get(f"/policy-checks/{started['check_id']}")
    second = client.post("/policy-checks")
    latest = client.get("/policy-checks/latest")

    assert polled.json()["status"] == "running"
    assert second.status_code == 409
    assert second.json() == {"detail": "a policy check is already running"}
    assert latest.json()["check_id"] == started["check_id"]  # latest shows a running check too
    assert latest.json()["status"] == "running"
    gate.set()
    assert wait_for(client, started["check_id"])["status"] == "done"
    assert client.app.state.policy_check_active is False


def test_a_new_check_can_start_when_the_last_one_is_done(watcher) -> None:
    client = watcher()
    first = run_check(client)

    second = run_check(client)

    assert second["check_id"] != first["check_id"] and second["status"] == "done"


def test_the_latest_check_is_what_the_get_returns(watcher) -> None:
    client = watcher()
    first = run_check(client)

    latest = client.get("/policy-checks/latest")

    assert latest.status_code == 200 and latest.json() == first
    second = run_check(client)
    assert client.get("/policy-checks/latest").json()["check_id"] == second["check_id"]
    assert client.get(f"/policy-checks/{first['check_id']}").json() == first  # older ones stay


def test_without_a_check_the_latest_is_404(watcher) -> None:
    response = watcher().get("/policy-checks/latest")

    assert response.status_code == 404
    assert response.json() == {"detail": "no policy check has been run yet"}


def test_an_unknown_check_id_is_404(watcher) -> None:
    response = watcher().get("/policy-checks/nope")

    assert response.status_code == 404 and response.json() == {"detail": "unknown policy check"}


def test_a_second_check_reuses_the_assessment_of_an_unchanged_difference(
    watcher, assessed,
) -> None:
    client = watcher()
    run_check(client)

    second = run_check(client)

    assert assessed == ["b_changed.md"]  # the model was asked once, for both checks
    changed = next(s for s in second["snapshots"] if s["status"] == "changed")
    assert changed["assessment_reused"] is True and second["cost_usd"] == 0.0


def test_a_check_does_not_touch_the_runs_or_start_the_graph(watcher, calls) -> None:
    client = watcher()

    run_check(client)

    assert calls == []  # no check node ran: it is a separate feature


def test_a_crashing_check_ends_as_error_with_a_fixed_text(watcher, monkeypatch) -> None:
    async def crash(*args, **kwargs):
        raise RuntimeError("boom with internal details")

    monkeypatch.setattr(service, "run_policy_check", crash)
    client = watcher()

    body = run_check(client)  # the client gets no exception: it happened in the task

    assert body["status"] == "error" and body["error"] == service.FAILED
    assert "internal details" not in str(body) and body["finished_at"] is not None
    assert client.app.state.policy_check_active is False
    assert client.post("/policy-checks").status_code == 202  # the slot is free again
    settle(client)


def test_a_check_that_was_running_at_startup_is_marked_as_error(watcher) -> None:
    client = watcher()
    lost = PolicyCheck(
        check_id="lost", status="running", created_at=datetime.now(UTC), model="m/agent"
    )

    async def restart() -> None:
        await insert_policy_check(client.app.state.db, lost)
        await fail_interrupted_checks(client.app.state.db)  # what the lifespan does on startup

    client.portal.call(restart)

    body = client.get("/policy-checks/lost").json()
    assert body["status"] == "error" and body["error"] == INTERRUPTED
    assert body["finished_at"] is not None


def test_the_post_has_its_own_ip_limit(watcher) -> None:
    client = watcher(rate_limit_policy_checks="1/hour")

    run_check(client)
    over = client.post("/policy-checks")

    assert over.status_code == 429 and "Rate limit exceeded" in over.json()["detail"]
    assert client.get("/policy-checks/latest").status_code == 200  # reading is not limited by it


def test_the_cost_of_a_check_counts_against_the_daily_budget(watcher) -> None:
    client = watcher(daily_budget_usd=0.01)  # a check costs 0.02

    run_check(client)
    refused = client.post("/policy-checks")

    assert refused.status_code == 429 and "Daily budget" in refused.json()["detail"]
    assert client.app.state.policy_check_active is False  # a refused POST frees the slot


def test_a_check_made_by_an_older_schema_is_ignored(watcher) -> None:
    client = watcher()

    async def store_old() -> None:
        db = client.app.state.db
        await db.execute(
            "INSERT INTO policy_checks (check_id, created_at, cost_usd, result_json) "
            "VALUES ('old', '2020-01-01T00:00:00+00:00', 0, '{\"old\": true}')"
        )
        await db.commit()

    client.portal.call(store_old)

    assert client.get("/policy-checks/latest").status_code == 404
    assert client.get("/policy-checks/old").status_code == 404
