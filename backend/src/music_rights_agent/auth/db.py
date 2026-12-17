"""fastapi-users database adapter over the shared aiosqlite connection (storage/users.py).

The library ships adapters for SQLAlchemy and others; the app already has one SQLite file and one
connection, so this adapter keeps the users there instead of opening a second engine on the file.
"""

import sqlite3
import uuid
from typing import Any

import aiosqlite
from fastapi_users import exceptions
from fastapi_users.db import BaseUserDatabase

from music_rights_agent.auth.models import User
from music_rights_agent.storage import users


def to_user(row: dict | None) -> User | None:
    if row is None:
        return None
    return User(**{**row, "id": uuid.UUID(row["id"])})


class SqliteUserDatabase(BaseUserDatabase[User, uuid.UUID]):
    def __init__(self, db: aiosqlite.Connection) -> None:
        self.db = db

    async def get(self, id: uuid.UUID) -> User | None:
        return to_user(await users.get_user(self.db, str(id)))

    async def get_by_email(self, email: str) -> User | None:
        return to_user(await users.get_user_by_email(self.db, email))

    async def create(self, create_dict: dict[str, Any]) -> User:
        user = User(id=uuid.uuid4(), **create_dict)
        try:
            await users.insert_user(
                self.db, str(user.id), user.email, user.hashed_password, user.is_active,
                user.is_superuser, user.is_verified,
            )
        except sqlite3.IntegrityError as exc:  # a second sign-up with the same address won the race
            raise exceptions.UserAlreadyExists() from exc
        return user

    async def update(self, user: User, update_dict: dict[str, Any]) -> User:
        await users.update_user(self.db, str(user.id), update_dict)
        for key, value in update_dict.items():
            setattr(user, key, value)
        return user

    async def delete(self, user: User) -> None:
        await users.delete_user(self.db, str(user.id))
