"""Access code for the /runs endpoints: one shared code in the X-Access-Code header."""

import logging
import secrets

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

logger = logging.getLogger(__name__)

# auto_error=False: the 401 is raised below, so missing and wrong codes get the same answer.
access_code_header = APIKeyHeader(
    name="X-Access-Code", auto_error=False, description="Shared access code (ACCESS_CODE)."
)


def warn_if_open(access_code: str) -> None:
    if not access_code:
        logger.warning("ACCESS_CODE is empty: the /runs endpoints are open. Local dev only.")


async def require_access_code(
    request: Request, code: str | None = Security(access_code_header)
) -> None:
    expected: str = request.app.state.settings.access_code
    if not expected:  # auth disabled (warned at startup)
        return
    # Compare bytes: compare_digest only takes ASCII str, and a header can hold other text.
    if code is None or not secrets.compare_digest(code.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong access code")
