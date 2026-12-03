"""Response of GET /auth/check."""

from pydantic import BaseModel


class AccessCheck(BaseModel):
    ok: bool = True  # the access code was accepted (a wrong code never gets this far: 401)
