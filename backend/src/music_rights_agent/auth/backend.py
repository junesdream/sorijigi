"""The login wiring: a JWT in an httpOnly cookie, checked against the users table.

One AuthKit per app (built from its Settings in create_app), so tests with different settings do
not share state. `get_user_manager` opens the manager on the app's shared connection per request.
"""

import secrets
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import AuthenticationBackend, CookieTransport, JWTStrategy

from music_rights_agent.auth.db import SqliteUserDatabase, to_user
from music_rights_agent.auth.manager import UserManager
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.storage.users import DEMO_OWNER_ID, get_user

COOKIE_NAME = "session"
MIN_SECRET_LENGTH = 32
NOT_SIGNED_IN = "not signed in"


@dataclass
class AuthKit:
    fastapi_users: FastAPIUsers[User, uuid.UUID]
    backend: AuthenticationBackend[User, uuid.UUID]
    secret: str
    # The dependency of every route that touches user data: the user of the session cookie (401
    # without one). With AUTH_DISABLED=true and no AUTH_SECRET nobody signs in and every request
    # is the demo owner's. One function per app, so FastAPI resolves it once per request.
    current_owner: Callable[..., Awaitable[User]]


def build_auth(settings: Settings) -> AuthKit:
    # Without a login (AUTH_DISABLED) nobody can sign in, so a throw-away secret is enough.
    secret = settings.auth_secret or secrets.token_urlsafe(MIN_SECRET_LENGTH)

    async def get_user_manager(request: Request) -> AsyncIterator[UserManager]:
        yield UserManager(SqliteUserDatabase(request.app.state.db), secret)

    def get_strategy() -> JWTStrategy[User, uuid.UUID]:
        return JWTStrategy(secret=secret, lifetime_seconds=settings.auth_session_hours * 3600)

    transport = CookieTransport(
        cookie_name=COOKIE_NAME,
        cookie_max_age=settings.auth_session_hours * 3600,
        cookie_secure=settings.auth_cookie_secure,
        cookie_httponly=True,
        cookie_samesite=settings.auth_cookie_samesite,
    )
    backend = AuthenticationBackend(name="cookie", transport=transport, get_strategy=get_strategy)
    fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [backend])
    session_user = fastapi_users.current_user(active=True, optional=True)

    async def current_owner(
        request: Request, user: Annotated[User | None, Depends(session_user)]
    ) -> User:
        if settings.auth_off:
            user = to_user(await get_user(request.app.state.db, DEMO_OWNER_ID))
        if user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, NOT_SIGNED_IN)
        request.state.user_id = str(user.id)  # the key of the per-user rate limits
        return user

    return AuthKit(fastapi_users, backend, secret, current_owner)
