"""Login required, invite code, startup checks, request limits, budgets, input limits and the
documented errors. The login routes themselves are in test_auth.py, ownership in test_owners.py."""

import logging

import pytest
from conftest import CODE, EMAIL, OTHER_EMAIL, VALID, sign_in
from fastapi.testclient import TestClient

from music_rights_agent.api.security import invite_code_ok

GUARDED_PREFIXES = ("/runs", "/catalogs", "/policy-checks", "/auth/me")  # all need a session
PUBLIC_PATHS = {
    "/health", "/docs", "/openapi.json", "/redoc", "/docs/oauth2-redirect",
    "/auth/login", "/auth/logout", "/auth/register",  # they sign in, out and up (see test_auth)
}


def test_no_session_is_401(make_client) -> None:
    client = make_client(user=None)

    assert client.post("/runs", json=VALID).status_code == 401
    assert client.get("/runs").status_code == 401
    assert client.get("/runs/anything").status_code == 401
    assert client.get("/runs/anything/stream").status_code == 401
    assert client.post("/runs/anything/review", json={"action": "approve"}).status_code == 401
    assert client.post("/catalogs", json={}).status_code == 401
    assert client.get("/catalogs/anything").status_code == 401
    assert client.post("/policy-checks").status_code == 401
    assert client.get("/policy-checks/latest").status_code == 401
    assert client.get("/policy-checks/anything").status_code == 401
    assert client.post("/policy-checks/anything/review", json={}).status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/runs").json() == {"detail": "not signed in"}


def test_the_access_code_header_no_longer_opens_anything(make_client) -> None:
    client = make_client(user=None, headers={"X-Access-Code": CODE})

    assert client.post("/runs", json=VALID).status_code == 401


def test_a_garbled_session_cookie_is_401(make_client) -> None:
    client = make_client(user=None)

    for token in ("garbage", "a.b.c", ""):
        client.cookies.set("session", token)
        assert client.get("/runs").status_code == 401, token


def test_a_token_signed_with_another_secret_is_401(make_client) -> None:
    other = make_client(auth_secret="another-secret-of-more-than-32-characters")
    forged = other.cookies.get("session")
    client = make_client(user=None)

    client.cookies.set("session", forged)

    assert client.get("/runs").status_code == 401


def test_health_and_docs_are_public(make_client) -> None:
    client = make_client(user=None)

    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_auth_is_off_only_with_auth_disabled_and_no_code(make_client, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        client = make_client(access_code="", auth_disabled=True)  # no login: the demo owner

        assert client.post("/runs", json=VALID).status_code == 201
    assert "AUTH_DISABLED=true and no ACCESS_CODE" in caplog.text


def test_empty_code_refuses_startup_without_auth_disabled(make_client) -> None:
    with pytest.raises(RuntimeError, match="ACCESS_CODE is empty"):
        make_client(access_code="")


@pytest.mark.parametrize("code", ["s3cr3t", "s3cr3t-abc"])
def test_short_code_refuses_startup_and_does_not_print_the_code(make_client, code) -> None:
    with pytest.raises(RuntimeError, match="too short") as error:
        make_client(access_code=code)

    assert code not in str(error.value)


@pytest.mark.parametrize("secret", ["", "too-short-secret"])
def test_a_missing_or_short_session_secret_refuses_startup(make_client, secret) -> None:
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        make_client(auth_secret=secret)


def test_the_session_secret_is_not_needed_without_a_login(make_client) -> None:
    client = make_client(access_code="", auth_disabled=True, auth_secret="")

    assert client.get("/runs").status_code == 200


def test_a_code_and_a_secret_of_the_minimum_length_start(make_client) -> None:
    code = "twelve-chars"
    assert len(code) == 12

    client = make_client(access_code=code, auth_secret="s" * 32)

    assert client.post("/runs", json=VALID).status_code == 201


def test_a_set_code_is_enforced_even_with_auth_disabled(make_client, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        client = make_client(user=None, auth_disabled=True)

        assert client.post("/runs", json=VALID).status_code == 401
    assert "AUTH_DISABLED is ignored" in caplog.text


def test_an_empty_setting_never_accepts_an_empty_invite_code() -> None:
    assert not invite_code_ok("", "")
    assert not invite_code_ok("anything", "")
    assert invite_code_ok(CODE, CODE)
    assert not invite_code_ok(CODE + "x", CODE)
    assert not invite_code_ok("kod-é", CODE)  # a code with other text is a no, not a crash


def _operations(client: TestClient) -> set[tuple[str, str]]:
    """(METHOD, path) of every operation in the app's OpenAPI schema."""
    http_methods = {"get", "post", "put", "patch", "delete"}
    return {
        (method.upper(), path)
        for path, item in client.app.openapi()["paths"].items()
        for method in item
        if method in http_methods
    }


def test_every_route_of_user_data_needs_a_session(make_client) -> None:
    client = make_client(user=None)
    # app.routes holds the included routers, not the routes: the OpenAPI paths list them all.
    runs = {(m, p) for m, p in _operations(client) if p.startswith(GUARDED_PREFIXES)}
    assert runs >= {
        ("POST", "/runs"),
        ("GET", "/runs"),
        ("GET", "/runs/{run_id}"),
        ("GET", "/runs/{run_id}/stream"),
        ("POST", "/runs/{run_id}/review"),
        ("POST", "/runs/{run_id}/audio"),
        ("POST", "/runs/{run_id}/upload-pack"),
        ("POST", "/catalogs"),
        ("GET", "/catalogs/{catalog_id}"),
        ("POST", "/policy-checks"),
        ("GET", "/policy-checks/latest"),
        ("GET", "/policy-checks/{check_id}"),
        ("POST", "/policy-checks/{check_id}/review"),
        ("GET", "/auth/me"),
    }  # the walk below must not pass because it found nothing

    for method, path in sorted(runs):
        url = path.replace("{run_id}", "anything").replace("{catalog_id}", "anything")
        url = url.replace("{check_id}", "anything")
        response = client.request(method, url, json={})
        assert response.status_code == 401, (method, path)


def test_nothing_outside_user_data_is_open_except_the_public_paths(client) -> None:
    paths = {p for _, p in _operations(client) if not p.startswith(GUARDED_PREFIXES)}

    assert paths <= PUBLIC_PATHS, paths - PUBLIC_PATHS


def test_anonymous_requests_use_up_the_ip_limit_on_every_route(make_client) -> None:
    client = make_client(user=None, rate_limit_api="3/minute")

    codes = [client.get("/runs/anything").status_code for _ in range(3)]
    over = client.post("/runs", json=VALID)

    assert codes == [401, 401, 401]
    assert over.status_code == 429
    assert "Rate limit exceeded" in over.json()["detail"]
    assert int(over.headers["Retry-After"]) > 0
    # Signing in does not help while the limit is used up, on any route.
    sign_in(client)
    assert client.get("/runs/anything").status_code == 429
    assert client.get("/runs/anything/stream").status_code == 429
    assert client.post("/auth/login", data={"username": EMAIL, "password": "x"}).status_code == 429


def test_the_ip_limit_does_not_touch_health_and_docs(make_client) -> None:
    client = make_client(user=None, rate_limit_api="1/minute")
    client.get("/runs/anything")

    assert client.get("/runs/anything").status_code == 429
    assert client.get("/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_a_bad_rate_for_the_ip_limit_fails_at_startup(make_client) -> None:
    with pytest.raises(ValueError):
        make_client(rate_limit_api="often")


def test_sixth_post_in_the_window_is_429(make_client) -> None:
    client = make_client()  # default limit: 5/hour

    codes = [client.post("/runs", json=VALID).status_code for _ in range(6)]

    assert codes == [201, 201, 201, 201, 201, 429]
    assert "Rate limit exceeded" in client.post("/runs", json=VALID).json()["detail"]


def test_rate_limit_comes_from_the_settings(make_client) -> None:
    client = make_client(rate_limit_runs="2/minute")

    assert [client.post("/runs", json=VALID).status_code for _ in range(3)] == [201, 201, 429]


def test_the_run_limit_is_per_user_not_per_ip(make_client) -> None:
    client = make_client(rate_limit_runs="1/hour")  # both users come from the same address
    assert [client.post("/runs", json=VALID).status_code for _ in range(2)] == [201, 429]

    sign_in(client, OTHER_EMAIL)
    assert client.post("/runs", json=VALID).status_code == 201
    assert client.post("/runs", json=VALID).status_code == 429
    sign_in(client, EMAIL)  # the first user is still over their own limit
    assert client.post("/runs", json=VALID).status_code == 429


def test_requests_without_a_session_do_not_use_up_the_run_limit(make_client) -> None:
    client = make_client(rate_limit_runs="1/hour")
    client.cookies.clear()
    for _ in range(3):
        assert client.post("/runs", json=VALID).status_code == 401
    sign_in(client)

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


def test_a_small_budget_is_not_rounded_to_zero_in_the_message(make_client) -> None:
    client = make_client(daily_budget_usd=0.004)
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")  # costs 0.03

    detail = client.post("/runs", json=VALID).json()["detail"]

    assert detail.startswith("Daily budget of $0.004 reached ($0.03 spent today")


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


def test_openapi_documents_the_errors_and_the_session_cookie(client) -> None:
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]

    assert set(paths["/runs"]["post"]["responses"]) >= {"201", "401", "422", "429"}
    assert set(paths["/runs/{run_id}"]["get"]["responses"]) >= {"200", "401", "404", "429"}
    assert set(paths["/runs/{run_id}/review"]["post"]["responses"]) >= {"401", "404", "409", "422"}
    pack = paths["/runs/{run_id}/upload-pack"]["post"]["responses"]
    assert set(pack) >= {"200", "401", "404", "409", "429", "502"}
    assert set(paths["/policy-checks"]["post"]["responses"]) >= {"202", "401", "409", "429"}
    assert set(paths["/policy-checks/latest"]["get"]["responses"]) >= {"200", "401", "404", "429"}
    one = paths["/policy-checks/{check_id}"]["get"]["responses"]
    assert set(one) >= {"200", "401", "404", "429"}
    review = paths["/policy-checks/{check_id}/review"]["post"]["responses"]
    assert set(review) >= {"200", "401", "404", "409", "422", "429"}
    stream = paths["/runs/{run_id}/stream"]["get"]["responses"]
    assert set(stream) >= {"200", "401", "404", "409", "429"}
    schemes = spec["components"]["securitySchemes"].values()
    assert any(s["type"] == "apiKey" and s["in"] == "cookie" for s in schemes)
    assert not any(s.get("name") == "X-Access-Code" for s in schemes)
