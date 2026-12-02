"""POST /policy-checks and GET /policy-checks/latest: storage, guards, budget, no network."""

import pytest
from policy_watch_helpers import policy_web, write_policies

from music_rights_agent.api import policy_checks as service
from music_rights_agent.policy_watch import runner
from music_rights_agent.schemas.policy_watch import ChangeAssessment

RELEVANT = ChangeAssessment(
    relevant=True, topics=["monetization"], confidence="medium",
    summary="The payout threshold changed.", reasoning="It changes who can monetize.",
)


@pytest.fixture
def assessed(monkeypatch) -> list[str]:
    """Replaces the model call; the list records the files it was asked about."""
    files: list[str] = []

    async def assess_change(snapshot, changes):
        files.append(snapshot.file)
        return RELEVANT, 0.02

    monkeypatch.setattr(runner, "assess_change", assess_change)
    return files


@pytest.fixture
def web(monkeypatch):
    """The fake web behind the HTTP client of the route (a real client would use the network)."""
    fake = policy_web()
    monkeypatch.setattr(service, "make_client", lambda timeout_s: fake.client())
    return fake


@pytest.fixture
def watcher(make_client, assessed, web):
    """A client whose data directory holds the fixture snapshots."""
    def build(**settings):
        client = make_client(**settings)
        write_policies(client.app.state.settings.policies_dir)
        return client

    return build


def test_a_check_is_run_stored_and_returned(watcher, assessed, web) -> None:
    client = watcher()

    response = client.post("/policy-checks")

    assert response.status_code == 201
    body = response.json()
    assert body["summary"] == {
        "total": 5, "unchanged": 1, "changed": 1, "relevant": 1, "not_comparable": 1, "errors": 2,
    }
    assert body["disclaimer"] == "Not legal advice." and body["cost_usd"] == pytest.approx(0.02)
    changed = next(s for s in body["snapshots"] if s["status"] == "changed")
    assert changed["file"] == "b_changed.md" and changed["assessment"]["topics"] == ["monetization"]
    assert assessed == ["b_changed.md"] and len(web.requested) == 4


def test_the_latest_check_is_what_the_get_returns(watcher, assessed) -> None:
    client = watcher()
    first = client.post("/policy-checks").json()

    latest = client.get("/policy-checks/latest")

    assert latest.status_code == 200 and latest.json() == first
    second = client.post("/policy-checks").json()
    assert client.get("/policy-checks/latest").json()["check_id"] == second["check_id"]
    assert second["check_id"] != first["check_id"]


def test_without_a_check_the_latest_is_404(watcher) -> None:
    response = watcher().get("/policy-checks/latest")

    assert response.status_code == 404
    assert response.json() == {"detail": "no policy check has been run yet"}


def test_a_second_check_reuses_the_assessment_of_an_unchanged_difference(
    watcher, assessed,
) -> None:
    client = watcher()
    client.post("/policy-checks")

    second = client.post("/policy-checks").json()

    assert assessed == ["b_changed.md"]  # the model was asked once, for both checks
    changed = next(s for s in second["snapshots"] if s["status"] == "changed")
    assert changed["assessment_reused"] is True and second["cost_usd"] == 0.0


def test_a_check_does_not_touch_the_runs_or_start_the_graph(watcher, calls) -> None:
    client = watcher()

    client.post("/policy-checks")

    assert calls == []  # no check node ran: it is a separate feature


def test_a_second_check_while_one_runs_is_409(watcher) -> None:
    client = watcher()
    client.app.state.policy_check_active = True

    response = client.post("/policy-checks")

    assert response.status_code == 409
    assert response.json() == {"detail": "a policy check is already running"}


def test_the_running_flag_is_cleared_when_a_check_crashes(watcher, monkeypatch) -> None:
    async def crash(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "run_policy_check", crash)
    client = watcher()

    with pytest.raises(RuntimeError):
        client.post("/policy-checks")

    assert client.app.state.policy_check_active is False


def test_the_post_has_its_own_ip_limit(watcher) -> None:
    client = watcher(rate_limit_policy_checks="1/hour")

    assert client.post("/policy-checks").status_code == 201
    over = client.post("/policy-checks")

    assert over.status_code == 429 and "Rate limit exceeded" in over.json()["detail"]
    assert client.get("/policy-checks/latest").status_code == 200  # reading is not limited by it


def test_the_cost_of_a_check_counts_against_the_daily_budget(watcher, assessed) -> None:
    client = watcher(daily_budget_usd=0.01)  # a check costs 0.02

    assert client.post("/policy-checks").status_code == 201
    refused = client.post("/policy-checks")

    assert refused.status_code == 429 and "Daily budget" in refused.json()["detail"]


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
