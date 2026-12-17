"""Which runs and catalogs are a user's, and the key of the per-user rate limits.

The dependency that says who is asking is `AuthKit.current_owner` (auth/backend.py). A run or
catalog of somebody else answers 404, exactly like one that does not exist, so ids reveal
nothing.
"""

from fastapi import HTTPException, Request, status
from slowapi.util import get_remote_address

from music_rights_agent.auth.models import User
from music_rights_agent.storage.runs import get_run


def owner_key(request: Request) -> str:
    """Rate-limit key: the signed-in user, the client IP only before there is one."""
    user_id = getattr(request.state, "user_id", None)
    return f"user:{user_id}" if user_id else get_remote_address(request)


async def owned_run(request: Request, run_id: str, user: User) -> dict:
    """The run, if it is `user`'s. 404 for an unknown run and for somebody else's."""
    run = await get_run(request.app.state.db, run_id)
    if run is None or run["owner_id"] != str(user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown run")
    return run
