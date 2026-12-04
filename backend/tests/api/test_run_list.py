"""GET /runs: the run history, newest first, with the fake checks (no LLM calls)."""

from datetime import UTC, datetime

import pytest
from catalog_helpers import ROW, create
from conftest import CODE, VALID

from music_rights_agent.schemas.run import RecheckReason
from music_rights_agent.storage.rechecks import mark_rechecks


def make_run(client, **changes) -> str:
    return client.post("/runs", json={**VALID, **changes}).json()["run_id"]


def history(client, **params) -> dict:
    response = client.get("/runs", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_an_empty_history_is_an_empty_page(client) -> None:
    assert history(client) == {"runs": [], "total": 0, "limit": 20, "offset": 0}


def test_runs_come_newest_first_with_title_artist_and_status(client) -> None:
    first = make_run(client, title="First")
    second = make_run(client, title="Second", artist="Other")

    page = history(client)

    assert [r["run_id"] for r in page["runs"]] == [second, first]
    newest = page["runs"][0]
    assert (newest["title"], newest["artist"], newest["status"]) == ("Second", "Other", "created")
    assert newest["verdicts"] == [] and newest["total_cost_usd"] == 0
    assert newest["needs_recheck"] is False and newest["catalog_id"] is None
    assert newest["created_at"]


def test_a_streamed_run_shows_a_verdict_per_check_and_its_cost(client) -> None:
    run_id = make_run(client)
    client.get(f"/runs/{run_id}/stream")  # the fake checks: license + both platforms, 0.01 each

    [run] = history(client)["runs"]

    assert run["status"] == "review_required"
    assert {(v["check"], v["verdict"]) for v in run["verdicts"]} == {
        ("license", "unclear"), ("spotify", "unclear"), ("youtube_channel", "unclear"),
    }
    assert run["total_cost_usd"] == pytest.approx(0.03) and run["cost_complete"] is True


def test_a_review_decision_shows_in_the_verdicts(client) -> None:
    run_id = make_run(client)
    client.get(f"/runs/{run_id}/stream")
    client.post(f"/runs/{run_id}/review", json={
        "action": "edit",
        "comment": "c",
        "overrides": [{"platform": "spotify", "verdict": "not_allowed", "note": "n"}],
    })

    [run] = history(client)["runs"]

    assert run["status"] == "done"
    assert {v["check"]: v["verdict"] for v in run["verdicts"]}["spotify"] == "not_allowed"


def test_limit_and_offset_page_through_the_runs_and_total_counts_all(client) -> None:
    ids = [make_run(client, title=f"Song {n}") for n in range(5)]
    newest_first = ids[::-1]

    page = history(client, limit=2, offset=1)

    assert [r["run_id"] for r in page["runs"]] == newest_first[1:3]
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 1)
    assert history(client, limit=2, offset=4)["runs"][0]["run_id"] == newest_first[4]
    assert history(client, offset=5)["runs"] == []


def test_the_status_filter_keeps_matching_runs_and_counts_them(client) -> None:
    waiting = make_run(client)
    paused = make_run(client)
    client.get(f"/runs/{paused}/stream")

    page = history(client, status="review_required")

    assert [r["run_id"] for r in page["runs"]] == [paused]
    assert page["total"] == 1
    assert [r["run_id"] for r in history(client, status="created")["runs"]] == [waiting]
    assert history(client, status="error")["total"] == 0


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"status": "nonsense"}, {"limit": "many"}],
)
def test_bad_parameters_are_422(client, params) -> None:
    assert client.get("/runs", params=params).status_code == 422


def test_runs_of_a_catalog_carry_its_id(client) -> None:
    created = create(client, ROW, ROW)
    loose = make_run(client)

    runs = history(client)["runs"]

    assert runs[0]["run_id"] == loose and runs[0]["catalog_id"] is None
    assert {r["catalog_id"] for r in runs[1:]} == {created["catalog_id"]}


def test_a_marked_run_needs_a_recheck_and_the_others_do_not(client) -> None:
    marked = make_run(client)
    plain = make_run(client)
    reason = RecheckReason(
        file="a.md", source="spotify", title="T", check_id="c1", summary="Changed.",
        marked_at=datetime.now(UTC),
    )
    client.portal.call(mark_rechecks, client.app.state.db, [marked], reason)

    flags = {r["run_id"]: r["needs_recheck"] for r in history(client)["runs"]}

    assert flags == {marked: True, plain: False}


def test_the_history_needs_the_access_code(make_client) -> None:
    client = make_client(headers={})

    assert client.get("/runs").status_code == 401
    assert client.get("/runs", headers={"X-Access-Code": "wrong"}).status_code == 401
    assert client.get("/runs", headers={"X-Access-Code": CODE}).status_code == 200


def test_the_history_counts_against_the_request_limit(make_client) -> None:
    client = make_client(rate_limit_api="2/minute")

    codes = [client.get("/runs").status_code for _ in range(3)]

    assert codes == [200, 200, 429]


def test_openapi_documents_the_history(client) -> None:
    operation = client.app.openapi()["paths"]["/runs"]["get"]

    assert {p["name"] for p in operation["parameters"]} == {"limit", "offset", "status"}
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/RunList"
    }
    assert {"401", "429"} <= set(operation["responses"])
