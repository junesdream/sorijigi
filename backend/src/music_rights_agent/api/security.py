"""Protection of the API: the invite code, the start check, the per-IP request limits and the
origin check that goes with a cookie login.

The service fails closed: it does not start without a strong invite code and a session secret
unless AUTH_DISABLED=true is set on purpose, and a request is counted against the IP limit before
anything else is checked, so a guessing run is slowed down like any other traffic.
"""

import logging
import secrets
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, status
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)

MIN_CODE_LENGTH = 12
MIN_SECRET_LENGTH = 32
API_LIMIT_SCOPE = "api"  # one counter for all routes, not one per URL
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
FORBIDDEN_ORIGIN = "untrusted origin"


def check_access_config(
    access_code: str, auth_disabled: bool, auth_secret: str = ""
) -> None:
    """Startup check. Raises RuntimeError for a missing or short code or secret (neither is ever
    logged).

    No code and AUTH_DISABLED=true: there is no login, every request is the demo owner's (local
    development and tests only). A code that is set is always enforced, even with
    AUTH_DISABLED=true: a flag that was left behind must not switch off a configured protection.
    The code is the invite code of the sign-up; the secret signs the session cookies."""
    if not access_code:
        if auth_disabled:
            logger.warning("AUTH_DISABLED=true and no ACCESS_CODE: there is no login at all.")
            return
        raise RuntimeError(
            "ACCESS_CODE is empty. Set a code of at least "
            f"{MIN_CODE_LENGTH} characters, or AUTH_DISABLED=true for local development only."
        )
    if auth_disabled:
        logger.warning("AUTH_DISABLED is ignored: ACCESS_CODE is set, so the login is required.")
    if len(access_code) < MIN_CODE_LENGTH:
        raise RuntimeError(
            f"ACCESS_CODE is too short ({len(access_code)} characters, "
            f"at least {MIN_CODE_LENGTH} are required)."
        )
    if len(auth_secret) < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"AUTH_SECRET is missing or too short (at least {MIN_SECRET_LENGTH} characters, "
            "e.g. `openssl rand -base64 48`): it signs the session cookies."
        )


def invite_code_ok(code: str, expected: str) -> bool:
    """True for the right invite code. An empty ACCESS_CODE (AUTH_DISABLED) accepts nothing: an
    empty code must not equal an empty setting."""
    # Compare bytes: compare_digest only takes ASCII str, and the code can hold other text.
    return bool(expected) and secrets.compare_digest(code.encode(), expected.encode())


def make_ip_limit(
    limiter: Limiter, rate: str, scope: str
) -> Callable[[Request], Awaitable[None]]:
    """Dependency: at most `rate` requests per client IP in `scope` (429 above it).

    `rate` is in slowapi syntax ("30/minute"); a bad value raises ValueError at startup. The
    request limit goes first on every route, so requests that are refused later count too."""
    item = parse(rate)

    async def limit_requests(request: Request) -> None:
        if not limiter.limiter.hit(item, scope, get_remote_address(request)):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Rate limit exceeded: {item}",
                headers={"Retry-After": str(item.get_expiry())},
            )

    return limit_requests


def make_origin_check(allowed: list[str]) -> Callable[[Request], Awaitable[None]]:
    """Dependency against cross-site request forgery: a request that changes something and comes
    from a page of another origin is refused (403), because the browser would attach the session
    cookie to it. Browsers always send `Origin` on such a request; a client without one (curl,
    a script) has no cookie that something else could use, so it is let through."""
    trusted = set(allowed)

    async def check_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin is not None and origin not in trusted:
            raise HTTPException(status.HTTP_403_FORBIDDEN, FORBIDDEN_ORIGIN)

    return check_origin
