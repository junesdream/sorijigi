"""The `users` table: the accounts of the login, in the same SQLite file as the runs.

Plain SQL on the shared aiosqlite connection (auth/db.py adapts it for fastapi-users). The demo
owner is a row that nobody can log in to: it owns the runs that existed before the login did, and
it is the owner of every request when AUTH_DISABLED=true. Functions take the open connection.
"""

import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import aiosqlite

DEMO_OWNER_ID = "00000000-0000-4000-8000-000000000001"
DEMO_EMAIL = "demo@demo.invalid"  # a reserved domain: the registration cannot create it

_KEYS = ("id", "email", "hashed_password", "is_active", "is_superuser", "is_verified")
_COLUMNS = ", ".join(_KEYS)  # fixed names, never user input
_UPDATABLE = {"email", "hashed_password", "is_active", "is_superuser", "is_verified"}


async def init_users_table(db: aiosqlite.Connection) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS users ("
        "id TEXT PRIMARY KEY, email TEXT NOT NULL, hashed_password TEXT NOT NULL, "
        "is_active INTEGER NOT NULL DEFAULT 1, is_superuser INTEGER NOT NULL DEFAULT 0, "
        "is_verified INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)"
    )
    # One account per address whatever its case: the login looks the address up the same way.
    await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (lower(email))")
    await db.commit()


def _user(row: Any) -> dict | None:
    if row is None:
        return None
    user = dict(zip(_KEYS, row, strict=True))
    for flag in ("is_active", "is_superuser", "is_verified"):
        user[flag] = bool(user[flag])
    return user


async def get_user(db: aiosqlite.Connection, user_id: str) -> dict | None:
    async with db.execute(f"SELECT {_COLUMNS} FROM users WHERE id = ?", (user_id,)) as cursor:
        return _user(await cursor.fetchone())


async def get_user_by_email(db: aiosqlite.Connection, email: str) -> dict | None:
    async with db.execute(
        f"SELECT {_COLUMNS} FROM users WHERE lower(email) = lower(?)", (email,)
    ) as cursor:
        return _user(await cursor.fetchone())


async def insert_user(
    db: aiosqlite.Connection, user_id: str, email: str, hashed_password: str,
    is_active: bool = True, is_superuser: bool = False, is_verified: bool = False,
) -> None:
    """Raises sqlite3.IntegrityError when the address (any case) or the id is taken."""
    await db.execute(
        f"INSERT INTO users ({_COLUMNS}, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, email, hashed_password, is_active, is_superuser, is_verified,
         datetime.now(UTC).isoformat()),
    )
    await db.commit()


async def update_user(db: aiosqlite.Connection, user_id: str, changes: dict[str, Any]) -> None:
    unknown = set(changes) - _UPDATABLE
    if unknown:  # the column names below come from this set, never from the caller
        raise ValueError(f"cannot update {sorted(unknown)}")
    if not changes:
        return
    assignments = ", ".join(f"{column} = ?" for column in changes)
    await db.execute(
        f"UPDATE users SET {assignments} WHERE id = ?", (*changes.values(), user_id)
    )
    await db.commit()


async def delete_user(db: aiosqlite.Connection, user_id: str) -> None:
    await db.execute("DELETE FROM users WHERE id = ?", (user_id,))
    await db.commit()


async def ensure_demo_user(db: aiosqlite.Connection, hash_password: Callable[[str], str]) -> None:
    """Create the demo owner once. Its password is random and thrown away and the account is
    inactive, so nobody can log in as it (auth/admin.py moves its runs to a real account)."""
    if await get_user(db, DEMO_OWNER_ID) is not None:
        return
    await insert_user(
        db, DEMO_OWNER_ID, DEMO_EMAIL, hash_password(secrets.token_urlsafe(32)), is_active=False
    )
