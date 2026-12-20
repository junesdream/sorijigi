"""Open sign-up (email and password), login, logout, the session cookie and the origin check."""

import pytest
from conftest import EMAIL, OTHER_EMAIL, PASSWORD, VALID, sign_in
from fastapi_users.authentication import JWTStrategy

from music_rights_agent.auth.backend import COOKIE_NAME
from music_rights_agent.auth.db import to_user
from music_rights_agent.auth.manager import make_password_helper
from music_rights_agent.config import Settings
from music_rights_agent.storage.users import DEMO_EMAIL, get_user_by_email, update_user

ORIGIN = "http://localhost:3000"  # the default of CORS_ORIGINS


def register(client, email=EMAIL, password=PASSWORD, **headers):
    body = {"email": email, "password": password}
    return client.post("/auth/register", json=body, headers=headers)


def login(client, email=EMAIL, password=PASSWORD, **headers):
    data = {"username": email, "password": password}
    return client.post("/auth/login", data=data, headers=headers)


def stored_user(client, email: str) -> dict | None:
    return client.portal.call(get_user_by_email, client.app.state.db, email)


@pytest.fixture
def anonymous(make_client):
    return make_client(user=None)


# ---- sign-up ----------------------------------------------------------------------------


def test_an_email_and_a_password_create_an_account_that_can_log_in(anonymous) -> None:
    created = register(anonymous, email="New.User@Example.com")

    assert created.status_code == 201
    body = created.json()
    assert body["email"] == "new.user@example.com" and body["is_demo"] is False
    assert set(body) == {"id", "email", "is_demo"}  # no hash, no flags
    assert login(anonymous, "new.user@example.com").status_code == 204


def test_an_invite_code_sent_by_an_old_page_is_ignored(anonymous) -> None:
    body = {"email": EMAIL, "password": PASSWORD, "invite_code": "anything"}

    assert anonymous.post("/auth/register", json=body).status_code == 201


def test_a_new_account_has_its_own_daily_budget(make_client, calls) -> None:
    client = make_client(user=None, user_daily_budget_usd=0.02)  # one fake run costs 0.03
    register(client)
    login(client)
    run_id = client.post("/runs", json=VALID).json()["run_id"]
    client.get(f"/runs/{run_id}/stream")

    refused = client.post("/runs", json=VALID)

    assert refused.status_code == 429 and "Your daily budget" in refused.json()["detail"]


def test_many_accounts_together_stay_under_the_service_budget(make_client, calls) -> None:
    client = make_client(user=None, daily_budget_usd=0.05)  # each account spends 0.03
    for email in (EMAIL, OTHER_EMAIL):
        register(client, email=email)
        login(client, email=email)
        run_id = client.post("/runs", json=VALID).json()["run_id"]
        client.get(f"/runs/{run_id}/stream")
    register(client, email="third@example.com")
    login(client, email="third@example.com")

    refused = client.post("/runs", json=VALID)  # a fresh account, but the day is spent

    assert refused.status_code == 429 and refused.json()["detail"].startswith("Daily budget")


def test_an_address_exists_once_whatever_its_case(anonymous) -> None:
    assert register(anonymous).status_code == 201

    again = register(anonymous, email=EMAIL.upper())

    assert again.status_code == 400
    assert again.json() == {"detail": "REGISTER_USER_ALREADY_EXISTS"}


@pytest.mark.parametrize("password", ["short", "x" * 9, "x" * 129])
def test_a_password_of_the_wrong_length_is_422(anonymous, password) -> None:
    assert register(anonymous, password=password).status_code == 422
    assert stored_user(anonymous, EMAIL) is None


def test_a_password_of_the_allowed_length_is_accepted(anonymous) -> None:
    assert register(anonymous, password="x" * 10).status_code == 201
    assert register(anonymous, email=OTHER_EMAIL, password="y" * 128).status_code == 201


@pytest.mark.parametrize("email", ["nobody", "a@", "a b@example.com", ""])
def test_a_bad_address_is_422(anonymous, email) -> None:
    assert register(anonymous, email=email).status_code == 422


def test_the_password_is_stored_as_an_argon2id_hash(anonymous) -> None:
    register(anonymous)

    hashed = stored_user(anonymous, EMAIL)["hashed_password"]

    assert hashed.startswith("$argon2id$") and PASSWORD not in hashed


def test_the_real_hasher_is_argon2id_with_the_documented_parameters() -> None:
    helper = make_password_helper()  # the fixture of the other tests only lowers the cost

    hashed = helper.hash(PASSWORD)

    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert helper.verify_and_update(PASSWORD, hashed)[0] is True
    assert helper.verify_and_update("other", hashed)[0] is False
    assert [type(h).__name__ for h in helper.password_hash.hashers] == ["Argon2Hasher"]


def test_nobody_can_sign_up_without_a_login(make_client) -> None:
    client = make_client(auth_disabled=True, auth_secret="")  # no login at all

    response = register(client)

    assert response.status_code == 403 and response.json() == {"detail": "SIGNUP_DISABLED"}
    assert stored_user(client, EMAIL) is None


def test_every_sign_up_uses_up_the_per_ip_limit(make_client) -> None:
    client = make_client(user=None, rate_limit_register="2/hour")

    codes = [register(client, email=f"user{i}@example.com").status_code for i in range(2)]
    taken = register(client, email="user0@example.com")  # a taken address counts too
    third = register(client, email="user2@example.com")

    assert codes == [201, 201]
    assert taken.status_code == 429 and third.status_code == 429
    assert stored_user(client, "user2@example.com") is None


# ---- login and logout -------------------------------------------------------------------


def test_login_sets_an_httponly_session_cookie(anonymous) -> None:
    register(anonymous)

    response = login(anonymous)

    cookie = response.headers["set-cookie"]
    assert response.status_code == 204 and response.content == b""  # no token in the body
    assert cookie.startswith(f"{COOKIE_NAME}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert "Max-Age=604800" in cookie  # AUTH_SESSION_HOURS=168
    assert "Secure" not in cookie  # the default is for local development over http


def test_the_cookie_can_be_secure_and_cross_site(make_client) -> None:
    client = make_client(user=None, auth_cookie_samesite="none", auth_cookie_secure=True)
    register(client)

    cookie = login(client).headers["set-cookie"]

    assert "Secure" in cookie and "SameSite=none" in cookie and "HttpOnly" in cookie


def test_a_cross_site_cookie_has_to_be_secure() -> None:
    with pytest.raises(ValueError, match="AUTH_COOKIE_SECURE"):
        Settings(_env_file=None, auth_cookie_samesite="none", auth_cookie_secure=False)


def test_the_session_length_comes_from_the_settings(make_client) -> None:
    client = make_client(user=None, auth_session_hours=2)
    register(client)

    assert "Max-Age=7200" in login(client).headers["set-cookie"]


def test_a_logged_in_client_is_signed_in(anonymous) -> None:
    register(anonymous)
    login(anonymous)

    me = anonymous.get("/auth/me")

    assert me.status_code == 200
    assert me.json()["email"] == EMAIL and me.json()["is_demo"] is False
    assert anonymous.post("/runs", json=VALID).status_code == 201


def test_wrong_password_and_unknown_user_get_the_same_answer(anonymous) -> None:
    register(anonymous)

    wrong = login(anonymous, password="not-the-password")
    unknown = login(anonymous, email="nobody@example.com")

    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json() == {"detail": "LOGIN_BAD_CREDENTIALS"}
    assert "set-cookie" not in wrong.headers and "set-cookie" not in unknown.headers


def test_the_address_of_the_login_is_not_case_sensitive(anonymous) -> None:
    register(anonymous)

    assert login(anonymous, email=EMAIL.upper()).status_code == 204


def test_the_demo_owner_cannot_log_in(anonymous) -> None:
    assert login(anonymous, email=DEMO_EMAIL, password=PASSWORD).status_code == 400
    assert stored_user(anonymous, DEMO_EMAIL)["is_active"] is False


def test_logout_ends_the_session_in_the_browser(anonymous) -> None:
    register(anonymous)
    login(anonymous)

    response = anonymous.post("/auth/logout")

    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert anonymous.get("/auth/me").status_code == 401


def test_logout_without_a_session_is_401(anonymous) -> None:
    assert anonymous.post("/auth/logout").status_code == 401


def test_a_deactivated_user_loses_the_session_at_once(anonymous) -> None:
    register(anonymous)
    login(anonymous)
    assert anonymous.get("/auth/me").status_code == 200
    user = stored_user(anonymous, EMAIL)

    anonymous.portal.call(update_user, anonymous.app.state.db, user["id"], {"is_active": False})

    assert anonymous.get("/auth/me").status_code == 401  # the token is still valid, the user not
    assert login(anonymous).status_code == 400


def test_an_expired_token_is_401(make_client) -> None:
    client = make_client()
    user = stored_user(client, EMAIL)

    async def expired() -> str:
        return await JWTStrategy(client.app.state.settings.auth_secret, -60).write_token(
            to_user(user)
        )

    client.cookies.set(COOKIE_NAME, client.portal.call(expired))

    assert client.get("/auth/me").status_code == 401


def test_login_attempts_are_limited_per_ip(make_client) -> None:
    client = make_client(user=None, rate_limit_login="2/minute")
    register(client)

    codes = [login(client, password="wrong-password").status_code for _ in range(2)]
    right = login(client)

    assert codes == [400, 400]
    assert right.status_code == 429 and int(right.headers["Retry-After"]) > 0


def test_a_new_session_replaces_the_old_one(anonymous) -> None:
    register(anonymous)
    register(anonymous, email=OTHER_EMAIL)
    login(anonymous)
    login(anonymous, email=OTHER_EMAIL)

    assert anonymous.get("/auth/me").json()["email"] == OTHER_EMAIL


def test_auth_off_makes_everybody_the_demo_owner(make_client) -> None:
    client = make_client(auth_disabled=True, auth_secret="")

    me = client.get("/auth/me").json()

    assert me["is_demo"] is True and me["email"] == DEMO_EMAIL


# ---- the origin check (cross-site request forgery) ---------------------------------------


def test_a_change_from_another_origin_is_refused_even_with_a_valid_session(client) -> None:
    sign_in(client)

    response = client.post("/runs", json=VALID, headers={"Origin": "https://evil.example"})

    assert response.status_code == 403 and response.json() == {"detail": "untrusted origin"}
    assert client.get("/runs").json()["total"] == 0  # nothing was created


def test_the_origin_null_of_a_sandboxed_page_is_refused(client) -> None:
    assert client.post("/runs", json=VALID, headers={"Origin": "null"}).status_code == 403


def test_the_frontend_origin_is_let_through(client) -> None:
    assert client.post("/runs", json=VALID, headers={"Origin": ORIGIN}).status_code == 201


def test_a_client_without_an_origin_header_is_let_through(client) -> None:
    assert client.post("/runs", json=VALID).status_code == 201  # curl, scripts: no browser cookie


def test_the_origin_of_the_login_form_is_checked_too(anonymous) -> None:
    register(anonymous)

    refused = login(anonymous, Origin="https://evil.example")
    allowed = login(anonymous, Origin=ORIGIN)

    assert refused.status_code == 403 and "set-cookie" not in refused.headers
    assert allowed.status_code == 204


def test_a_read_from_another_origin_is_not_blocked_here(client) -> None:
    # Reading is the browser's CORS rule; GET changes nothing, so the check lets it through.
    assert client.get("/runs", headers={"Origin": "https://evil.example"}).status_code == 200


def test_the_allowed_origins_come_from_cors_origins(make_client) -> None:
    client = make_client(cors_origins="https://app.example, https://alias.example")

    for origin, expected in (("https://alias.example", 201), (ORIGIN, 403)):
        assert client.post("/runs", json=VALID, headers={"Origin": origin}).status_code == expected


def test_cors_answers_credentialed_requests_for_the_frontend_only(client) -> None:
    ok = client.options(
        "/runs", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"}
    )
    other = client.options(
        "/runs", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )

    assert ok.headers["access-control-allow-origin"] == ORIGIN
    assert ok.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in other.headers
