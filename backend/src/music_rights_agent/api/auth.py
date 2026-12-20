"""The auth routes of ours: POST /auth/register and GET /auth/me. POST /auth/login and
POST /auth/logout are fastapi-users' (api/main.py includes them; the session is a JWT in an
httpOnly cookie). Register is ours for its own per-IP limit, its error codes and its schema
(email and password only: the sign-up is open, the budgets hold the cost)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi_users import exceptions
from fastapi_users.router.common import ErrorCode
from fastapi_users.schemas import BaseUserCreate
from slowapi import Limiter

from music_rights_agent.api import responses
from music_rights_agent.api.security import make_ip_limit
from music_rights_agent.auth.backend import AuthKit
from music_rights_agent.auth.manager import UserManager
from music_rights_agent.auth.models import User
from music_rights_agent.config import Settings
from music_rights_agent.schemas.auth import RegisterRequest, UserRead
from music_rights_agent.storage.users import DEMO_OWNER_ID

# `detail` values the frontend turns into sentences (the login ones are the library's).
ALREADY_REGISTERED = ErrorCode.REGISTER_USER_ALREADY_EXISTS
SIGNUP_DISABLED = "SIGNUP_DISABLED"  # AUTH_DISABLED: there is no login, so no account to make


def user_read(user: User) -> UserRead:
    return UserRead(id=str(user.id), email=user.email, is_demo=str(user.id) == DEMO_OWNER_ID)


def create_router(kit: AuthKit, limiter: Limiter, settings: Settings) -> APIRouter:
    """The routes of /auth that are ours. The guard (request limit, origin check) is applied
    where the router is included; the sign-up has its own, stricter limit here."""
    router = APIRouter(prefix="/auth", tags=["auth"])
    register_limit = make_ip_limit(limiter, settings.rate_limit_register, "register")

    @router.post(
        "/register",
        status_code=status.HTTP_201_CREATED,
        response_model=UserRead,
        dependencies=[Depends(register_limit)],  # every attempt counts, taken addresses too
        responses={**responses.FORBIDDEN_SIGNUP, **responses.ALREADY_REGISTERED,
                   **responses.UNPROCESSABLE_INPUT, **responses.RATE_LIMITED_AUTH},
    )
    async def register(
        request: Request, body: RegisterRequest,
        user_manager: Annotated[UserManager, Depends(kit.fastapi_users.get_user_manager)],
    ) -> UserRead:
        """Create an account with an email and a password; it can log in right away
        (POST /auth/login). Open to anyone: the per-IP limit (RATE_LIMIT_REGISTER) slows down
        mass sign-ups and the daily budgets cap what the accounts can spend."""
        if settings.auth_off:
            raise HTTPException(status.HTTP_403_FORBIDDEN, SIGNUP_DISABLED)
        try:
            user = await user_manager.create(
                BaseUserCreate(email=body.email, password=body.password), safe=True,
                request=request,
            )
        except exceptions.UserAlreadyExists as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, ALREADY_REGISTERED) from exc
        return user_read(user)

    @router.get("/me", responses={**responses.UNAUTHORIZED})
    async def me(user: Annotated[User, Depends(kit.current_owner)]) -> UserRead:
        """The signed-in user (401 without a session). The frontend asks this to know whether to
        show the login."""
        return user_read(user)

    return router
