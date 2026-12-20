"""API models of the login routes (the login and logout routes themselves are fastapi-users')."""

from pydantic import BaseModel, EmailStr, Field, field_validator

EMAIL_MAX_LENGTH = 254
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128  # argon2 hashes what it gets: a cap keeps a request cheap


class RegisterRequest(BaseModel):
    """Sign-up: the address and a password (open: no invite code, see docs/design/security.md)."""

    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.lower()


class UserRead(BaseModel):
    """The signed-in user: what the frontend shows and nothing it could misuse."""

    id: str
    email: str
    is_demo: bool = False  # the demo owner (AUTH_DISABLED=true): owns the legacy runs
