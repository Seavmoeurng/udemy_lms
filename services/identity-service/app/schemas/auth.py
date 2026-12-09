import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from app.schemas.user import UserResponse

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email_format(value: str) -> str:
    normalized = value.strip().lower()
    if len(normalized) > 255 or not EMAIL_REGEX.match(normalized):
        raise ValueError("must be a valid email address")
    return normalized


EmailField = Annotated[str, AfterValidator(validate_email_format)]


class RegisterRequest(BaseModel):
    email: EmailField
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=255)
    role: Literal["STUDENT", "INSTRUCTOR"] = "STUDENT"


class LoginRequest(BaseModel):
    email: EmailField
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=1)


class AuthResponse(BaseModel):
    user: UserResponse
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class MessageResponse(BaseModel):
    message: str
