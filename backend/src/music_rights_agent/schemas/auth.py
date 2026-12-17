"""API models of the login routes (the login and logout routes themselves are fastapi-users')."""

from pydantic import BaseModel, EmailStr, Field, field_validator

EMAIL_MAX_LENGTH = 254
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128  # argon2 hashes what it gets: a cap keeps a request cheap
INVITE_CODE_MAX_LENGTH = 200


class RegisterRequest(BaseModel):
    """Sign-up: the address, a password and the invite code (the service's ACCESS_CODE)."""

    email: EmailStr = Field(max_length=EMAIL_MAX_LENGTH)
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    invite_code: str = Field(min_length=1, max_length=INVITE_CODE_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return value.lower()


class UserRead(BaseModel):
    """The signed-in user: what the frontend shows and nothing it could misuse."""

    id: str
    email: str
    is_demo: bool = False  # the demo owner (AUTH_DISABLED=true): owns the legacy runs
