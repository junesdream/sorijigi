"""Protection of the API: the start check, the per-IP request limits and the origin check that
goes with a cookie login.

The service fails closed: it does not start without a strong session secret unless
AUTH_DISABLED=true is set on purpose, and a request is counted against the IP limit before
anything else is checked, so a guessing run is slowed down like any other traffic.
"""

import logging
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, status
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)

MIN_SECRET_LENGTH = 32
API_LIMIT_SCOPE = "api"  # one counter for all routes, not one per URL
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
FORBIDDEN_ORIGIN = "untrusted origin"


def check_access_config(auth_disabled: bool, auth_secret: str) -> None:
    """Startup check. Raises RuntimeError for a missing or short secret (it is never logged).

    No secret and AUTH_DISABLED=true: there is no login, every request is the demo owner's (local
    development and tests only). A secret that is set always means the login is required, even
    with AUTH_DISABLED=true: a flag that was left behind must not switch the login off. The
    secret signs the session cookies."""
    if not auth_secret:
        if auth_disabled:
            logger.warning("AUTH_DISABLED=true and no AUTH_SECRET: there is no login at all.")
            return
        raise RuntimeError(
            "AUTH_SECRET is empty. Set one of at least "
            f"{MIN_SECRET_LENGTH} characters (e.g. `openssl rand -base64 48`), or "
            "AUTH_DISABLED=true for local development only."
        )
    if auth_disabled:
        logger.warning("AUTH_DISABLED is ignored: AUTH_SECRET is set, so the login is required.")
    if len(auth_secret) < MIN_SECRET_LENGTH:
        raise RuntimeError(
            f"AUTH_SECRET is missing or too short (at least {MIN_SECRET_LENGTH} characters, "
            "e.g. `openssl rand -base64 48`): it signs the session cookies."
        )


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
