"""GET /auth/check: tells the login form at once whether the access code is right.

It does nothing itself: the guard (IP limit, then the code) is applied where the router is
included, so a wrong code is a 401 and counts against the IP limit like on every other route.
"""

from fastapi import APIRouter

from music_rights_agent.api import responses
from music_rights_agent.schemas.auth import AccessCheck

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/check", responses={**responses.UNAUTHORIZED})
def check_access_code() -> AccessCheck:
    """200 when the X-Access-Code header is right (or auth is disabled); 401 otherwise."""
    return AccessCheck()
