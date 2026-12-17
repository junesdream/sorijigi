"""The user as fastapi-users sees it (its UserProtocol): a plain dataclass, no ORM."""

import uuid
from dataclasses import dataclass


@dataclass
class User:
    id: uuid.UUID
    email: str
    hashed_password: str
    is_active: bool = True
    is_superuser: bool = False
    is_verified: bool = False
