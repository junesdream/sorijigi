"""Catalog mode: POST /catalogs and GET /catalogs/{id}. Real lifespan and SQLite, fake checks."""

import pytest
from catalog_helpers import BAD_CODE, ROW, create, csv_bytes, stored, stream, upload
from conftest import CODE, VALID

from music_rights_agent.config import Settings
from music_rights_agent.storage.runs import get_run

# --- POST /catalogs --------------------------------------------------------------------------


def test_one_run_per_row_with_a_shared_catalog_id_and_budget(make_client) -> None:
    client = make_client(catalog_budget_usd=0.75)

    body = create(client, ROW, "Song B,Other Artist,udio,deezer,false")

    assert len(body["catalog_id"]) == 32
    assert body["budget_usd"] == 0.75
    assert [(r["row"], r["title"], r["artist"], r["status"]) for r in body["runs"]] == [
        (1, "Song A", "Artist", "created"),
        (2, "Song B", "Other Artist", "created"),
    ]
    assert [r["target_platforms"] for r in body["runs"]] == [
        ["spotify", "youtube_channel"], ["deezer"],
    ]
    ids = [r["run_id"] for r in body["runs"]]
    assert len(set(ids)) == 2 and all(len(i) == 32 for i in ids)
    for run_id in ids:  # the runs are stored with the catalog's id
        row = client.portal.call(get_run, client.app.state.db, run_id)
        assert row is not None and row["catalog_id"] == body["catalog_id"]
    assert stored(client, "catalogs") == 1


def test_the_runs_are_ordinary_runs_with_the_validated_input(client) -> None:
    body = create(client, ROW)

    run = client.get(f"/runs/{body['runs'][0]['run_id']}").json()

    assert run["status"] == "created"
    assert run["input"]["title"] == "Song A"
    assert run["input"]["target_platforms"] == ["spotify", "youtube_channel"]
    assert run["input"]["monetize"] is True


def test_creating_a_catalog_starts_no_graph(client, calls) -> None:
    create(client, ROW, ROW)

    assert calls == []


# --- guards ----------------------------------------------------------------------------------


def test_no_or_wrong_code_is_401_and_nothing_is_created(make_client) -> None:
    client = make_client(headers={})

    for headers in ({}, BAD_CODE):
        assert upload(client, csv_bytes(ROW), headers=headers).status_code == 401
        assert client.get("/catalogs/anything", headers=headers).status_code == 401
    assert stored(client, "catalogs") == 0 and stored(client, "runs") == 0


def test_the_right_code_in_a_header_creates_a_catalog(make_client) -> None:
    client = make_client(headers={})

    assert upload(client, csv_bytes(ROW), headers={"X-Access-Code": CODE}).status_code == 201


def test_the_catalog_limit_comes_from_the_settings(make_client) -> None:
    client = make_client(rate_limit_catalogs="2/minute")

    codes = [upload(client, csv_bytes(ROW)).status_code for _ in range(3)]

    assert codes == [201, 201, 429]
    assert "Rate limit exceeded" in upload(client, csv_bytes(ROW)).json()["detail"]
    assert stored(client, "catalogs") == 2


def test_the_default_catalog_limit_is_two_an_hour() -> None:
    assert Settings(_env_file=None).rate_limit_catalogs == "2/hour"


def test_requests_without_the_code_do_not_use_up_the_catalog_limit(make_client) -> None:
    client = make_client(rate_limit_catalogs="1/hour")
    assert upload(client, csv_bytes(ROW), headers=BAD_CODE).status_code == 401

    assert upload(client, csv_bytes(ROW)).status_code == 201


def test_the_request_limit_counts_catalog_routes_too(make_client) -> None:
    client = make_client(headers={}, rate_limit_api="2/minute")
    client.get("/runs/anything", headers=BAD_CODE)
    client.get("/catalogs/anything", headers=BAD_CODE)

    response = upload(client, csv_bytes(ROW), headers={"X-Access-Code": CODE})

    assert response.status_code == 429  # one counter for all routes, the right code does not help


def test_the_daily_budget_stops_new_catalogs(make_client, calls) -> None:
    client = make_client(daily_budget_usd=0.02)  # one fake run costs 0.03
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    stream(client, run_id)  # ends paused and stores its cost
    calls.clear()

    response = upload(client, csv_bytes(ROW))

    assert response.status_code == 429
    assert "Daily budget" in response.json()["detail"]
    assert stored(client, "catalogs") == 0 and calls == []


# --- GET /catalogs/{id} ----------------------------------------------------------------------


def test_unknown_catalog_is_404(client) -> None:
    response = client.get("/catalogs/unknown")

    assert response.status_code == 404
    assert response.json() == {"detail": "unknown catalog"}


def test_a_new_catalog_lists_its_tracks_as_created(make_client) -> None:
    client = make_client(catalog_budget_usd=0.5)
    created = create(client, ROW, "Song B,Artist,udio,deezer,false")

    view = client.get(f"/catalogs/{created['catalog_id']}").json()

    assert view["catalog_id"] == created["catalog_id"]
    assert view["budget_usd"] == 0.5 and view["total_cost_usd"] == 0.0
    assert [(t["row"], t["title"], t["status"], t["verdicts"]) for t in view["tracks"]] == [
        (1, "Song A", "created", []),
        (2, "Song B", "created", []),
    ]
    assert [t["target_platforms"] for t in view["tracks"]] == [
        ["spotify", "youtube_channel"], ["deezer"],
    ]
    assert [t["run_id"] for t in view["tracks"]] == [r["run_id"] for r in created["runs"]]


def test_the_view_names_the_ai_tool_of_each_track(make_client) -> None:
    client = make_client()
    created = create(
        client, ROW, "Song B,Artist,none,deezer,false", "Song C,Artist,udio,deezer,false"
    )

    view = client.get(f"/catalogs/{created['catalog_id']}").json()

    assert [t["ai_tool"] for t in view["tracks"]] == ["suno", "none", "udio"]


def test_the_view_shows_status_verdicts_and_cost_of_a_streamed_track(client) -> None:
    created = create(client, ROW, ROW)
    first, second = (r["run_id"] for r in created["runs"])
    stream(client, first)  # the fake checks: license + both platforms, 0.01 each

    view = client.get(f"/catalogs/{created['catalog_id']}").json()

    done, waiting = view["tracks"]
    assert done["run_id"] == first and done["status"] == "review_required"
    assert {(v["check"], v["verdict"], v["monetization"]) for v in done["verdicts"]} == {
        ("license", "unclear", "unclear"),
        ("spotify", "unclear", "unclear"),
        ("youtube_channel", "unclear", "unclear"),
    }
    assert done["total_cost_usd"] == pytest.approx(0.03) and done["cost_complete"] is True
    assert waiting["run_id"] == second and waiting["status"] == "created"
    assert view["total_cost_usd"] == pytest.approx(0.03)


def test_a_review_decision_shows_in_the_catalog(client) -> None:
    created = create(client, ROW)
    run_id = created["runs"][0]["run_id"]
    stream(client, run_id)
    client.post(f"/runs/{run_id}/review", json={
        "action": "edit",
        "comment": "c",
        "overrides": [{"platform": "spotify", "verdict": "not_allowed", "note": "n"}],
    })

    track = client.get(f"/catalogs/{created['catalog_id']}").json()["tracks"][0]

    assert track["status"] == "done"
    verdicts = {v["check"]: v["verdict"] for v in track["verdicts"]}
    assert verdicts == {
        "license": "unclear", "spotify": "not_allowed", "youtube_channel": "unclear",
    }


def test_catalogs_are_separate_from_each_other_and_from_runs(client) -> None:
    first = create(client, ROW)
    second = create(client, ROW, ROW)

    assert len(client.get(f"/catalogs/{first['catalog_id']}").json()["tracks"]) == 1
    assert len(client.get(f"/catalogs/{second['catalog_id']}").json()["tracks"]) == 2
    assert client.get(f"/runs/{first['catalog_id']}").status_code == 404


# --- shared budget ---------------------------------------------------------------------------


def test_the_catalog_budget_refuses_tracks_that_have_not_started(make_client, calls) -> None:
    client = make_client(catalog_budget_usd=0.02)  # one fake run costs 0.03
    created = create(client, ROW, ROW, ROW)
    first, second, third = (r["run_id"] for r in created["runs"])
    assert stream(client, first).status_code == 200
    ran = list(calls)

    refused = stream(client, second)

    assert refused.status_code == 429
    assert refused.json()["detail"].startswith("Catalog budget of $0.02 reached")
    assert stream(client, third).status_code == 429
    assert calls == ran  # no node of the refused tracks ran
    assert client.get(f"/runs/{second}").json()["status"] == "created"  # still startable later


def test_a_started_track_can_still_be_resumed_when_the_budget_is_used_up(make_client) -> None:
    client = make_client(catalog_budget_usd=0.02)
    created = create(client, ROW)
    run_id = created["runs"][0]["run_id"]
    assert stream(client, run_id).status_code == 200  # paused at the review, 0.03 spent

    again = stream(client, run_id)

    assert again.status_code == 200
    assert "review_required" in again.text


def test_tracks_run_while_the_catalog_budget_is_left(make_client) -> None:
    client = make_client(catalog_budget_usd=0.05)  # the first run costs 0.03
    created = create(client, ROW, ROW, ROW)
    ids = [r["run_id"] for r in created["runs"]]

    codes = [stream(client, run_id).status_code for run_id in ids]

    assert codes == [200, 200, 429]  # 0.03 < 0.05, then 0.06 >= 0.05


def test_the_catalog_budget_does_not_touch_other_runs_or_catalogs(make_client) -> None:
    client = make_client(catalog_budget_usd=0.02)
    full = create(client, ROW, ROW)
    stream(client, full["runs"][0]["run_id"])
    other = create(client, ROW)
    single = client.post("/runs", json=VALID).json()["run_id"]

    assert stream(client, full["runs"][1]["run_id"]).status_code == 429
    assert stream(client, other["runs"][0]["run_id"]).status_code == 200
    assert stream(client, single).status_code == 200


# --- docs ------------------------------------------------------------------------------------


def test_openapi_documents_the_catalog_routes(client) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    post = paths["/catalogs"]["post"]
    assert set(post["responses"]) >= {"201", "401", "413", "422", "429"}
    assert "multipart/form-data" in post["requestBody"]["content"]
    assert set(paths["/catalogs/{catalog_id}"]["get"]["responses"]) >= {"200", "401", "404", "429"}
