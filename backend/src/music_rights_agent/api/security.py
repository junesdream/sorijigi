"""Protection of the /runs endpoints: one shared access code and a per-IP request limit.

The service fails closed: it does not start without a strong code unless AUTH_DISABLED=true is
set on purpose, and a request is counted against the IP limit before its code is checked, so a
guessing run is slowed down like any other traffic.
"""

import logging
import secrets
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)

MIN_CODE_LENGTH = 12
API_LIMIT_SCOPE = "runs-api"  # one counter for all /runs routes, not one per URL

# auto_error=False: the 401 is raised below, so missing and wrong codes get the same answer.
access_code_header = APIKeyHeader(
    name="X-Access-Code", auto_error=False, description="Shared access code (ACCESS_CODE)."
)


def check_access_config(access_code: str, auth_disabled: bool) -> None:
    """Startup check. Raises RuntimeError for a missing or short code (the code is never logged).

    No code and AUTH_DISABLED=true: the endpoints are open (local development and tests only).
    A code that is set is always enforced, even with AUTH_DISABLED=true: a flag that was left
    behind must not switch off a configured protection."""
    if not access_code:
        if auth_disabled:
            logger.warning("AUTH_DISABLED=true and no ACCESS_CODE: the /runs endpoints are open.")
            return
        raise RuntimeError(
            "ACCESS_CODE is empty. Set a code of at least "
            f"{MIN_CODE_LENGTH} characters, or AUTH_DISABLED=true for local development only."
        )
    if auth_disabled:
        logger.warning("AUTH_DISABLED is ignored: ACCESS_CODE is set, so the code is required.")
    if len(access_code) < MIN_CODE_LENGTH:
        raise RuntimeError(
            f"ACCESS_CODE is too short ({len(access_code)} characters, "
            f"at least {MIN_CODE_LENGTH} are required)."
        )


def make_api_rate_limit(limiter: Limiter, rate: str) -> Callable[[Request], Awaitable[None]]:
    """Dependency: at most `rate` requests per client IP over all /runs routes (429 above it).

    Put it before require_access_code, so requests with a wrong or missing code count too.
    `rate` is in slowapi syntax ("30/minute"); a bad value raises ValueError at startup."""
    item = parse(rate)

    async def limit_api_requests(request: Request) -> None:
        if not limiter.limiter.hit(item, API_LIMIT_SCOPE, get_remote_address(request)):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Rate limit exceeded: {item}",
                headers={"Retry-After": str(item.get_expiry())},
            )

    return limit_api_requests


async def require_access_code(
    request: Request, code: str | None = Security(access_code_header)
) -> None:
    settings = request.app.state.settings
    expected: str = settings.access_code
    if not expected:
        if settings.auth_disabled:  # allowed at startup (check_access_config)
            return
        # Not reachable after a normal startup; if it happens anyway, nothing gets in. An empty
        # header would otherwise equal an empty code.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong access code")
    # Compare bytes: compare_digest only takes ASCII str, and a header can hold other text.
    if code is None or not secrets.compare_digest(code.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong access code")
