"""The user manager of fastapi-users: argon2id password hashes, UUID ids, nothing else custom."""

import uuid

from fastapi_users import BaseUserManager, UUIDIDMixin
from fastapi_users.password import PasswordHelper
from pwdlib import PasswordHash

from music_rights_agent.auth.db import SqliteUserDatabase
from music_rights_agent.auth.models import User


def make_password_helper() -> PasswordHelper:
    """Argon2id only (the library default also accepts bcrypt hashes; nothing here ever wrote
    one). pwdlib's recommended parameters are those of argon2-cffi (RFC 9106: 64 MiB, 3 passes,
    4 lanes), and a login rehashes a password when the parameters are raised later."""
    return PasswordHelper(PasswordHash.recommended())


PASSWORD_HELPER = make_password_helper()


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    """There is no e-mail: no verification and no password reset (docs/design/security.md), so
    the token secrets of the base class are never used."""

    def __init__(self, user_db: SqliteUserDatabase, secret: str) -> None:
        super().__init__(user_db, PASSWORD_HELPER)
        self.reset_password_token_secret = secret
        self.verification_token_secret = secret
