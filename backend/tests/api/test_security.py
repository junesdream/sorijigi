"""Access code, rate limit, daily budget, input limits and the documented errors."""

import logging

from conftest import CODE, VALID

BAD_CODE = {"X-Access-Code": "wrong"}


def test_no_code_is_401(make_client) -> None:
    client = make_client(headers={})

    assert client.post("/runs", json=VALID).status_code == 401
    assert client.get("/runs/anything").status_code == 401
    assert client.get("/runs/anything/stream").status_code == 401
    assert client.post("/runs/anything/review", json={"action": "approve"}).status_code == 401


def test_wrong_code_is_401(make_client) -> None:
    response = make_client(headers=BAD_CODE).post("/runs", json=VALID)

    assert response.status_code == 401
    assert response.json() == {"detail": "missing or wrong access code"}


def test_non_ascii_code_is_401_not_a_crash(make_client) -> None:
    client = make_client(headers={})

    response = client.post("/runs", json=VALID, headers={"X-Access-Code": "kod-é".encode()})

    assert response.status_code == 401


def test_right_code_creates_a_run(make_client) -> None:
    client = make_client(headers={"X-Access-Code": CODE})

    assert client.post("/runs", json=VALID).status_code == 201


def test_health_and_docs_are_public(make_client) -> None:
    client = make_client(headers={})

    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_auth_is_off_when_the_access_code_is_empty(make_client, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        client = make_client(headers={}, access_code="")

        assert client.post("/runs", json=VALID).status_code == 201
    assert "ACCESS_CODE is empty" in caplog.text


def test_sixth_post_in_the_window_is_429(make_client) -> None:
    client = make_client()  # default limit: 5/hour

    codes = [client.post("/runs", json=VALID).status_code for _ in range(6)]

    assert codes == [201, 201, 201, 201, 201, 429]
    assert "Rate limit exceeded" in client.post("/runs", json=VALID).json()["detail"]


def test_rate_limit_comes_from_the_settings(make_client) -> None:
    client = make_client(rate_limit_runs="2/minute")

    assert [client.post("/runs", json=VALID).status_code for _ in range(3)] == [201, 201, 429]


def test_requests_without_the_code_do_not_use_up_the_limit(make_client) -> None:
    client = make_client(rate_limit_runs="1/hour")
    for _ in range(3):
        assert client.post("/runs", json=VALID, headers=BAD_CODE).status_code == 401

    assert client.post("/runs", json=VALID).status_code == 201


def test_budget_reached_is_429_and_no_run_is_created(make_client, calls) -> None:
    client = make_client(daily_budget_usd=0.02)  # one fake run costs 0.03
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")  # the run ends (paused) and stores its cost
    calls.clear()

    response = client.post("/runs", json=VALID)

    assert response.status_code == 429
    assert "Daily budget" in response.json()["detail"]
    assert calls == []  # no graph start


def test_budget_not_reached_still_creates_runs(make_client) -> None:
    client = make_client(daily_budget_usd=0.05)
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")  # costs 0.03

    assert client.post("/runs", json=VALID).status_code == 201


def test_too_long_notes_are_422(client) -> None:
    assert client.post("/runs", json={**VALID, "notes": "x" * 1001}).status_code == 422
    assert client.post("/runs", json={**VALID, "title": "x" * 201}).status_code == 422


def test_too_many_list_items_are_422(client) -> None:
    platforms = ["spotify", "youtube_channel"] * 4

    assert client.post("/runs", json={**VALID, "target_platforms": platforms}).status_code == 422


def test_openapi_documents_the_errors_and_the_access_code(client) -> None:
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]

    assert set(paths["/runs"]["post"]["responses"]) >= {"201", "401", "422", "429"}
    assert set(paths["/runs/{run_id}"]["get"]["responses"]) >= {"200", "401", "404"}
    assert set(paths["/runs/{run_id}/review"]["post"]["responses"]) >= {"401", "404", "409", "422"}
    assert set(paths["/runs/{run_id}/stream"]["get"]["responses"]) >= {"200", "401", "404", "409"}
    schemes = spec["components"]["securitySchemes"].values()
    assert any(s["type"] == "apiKey" and s["name"] == "X-Access-Code" for s in schemes)
