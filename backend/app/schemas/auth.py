"""Esquemas de autenticacion (docs/CONTRACT_PHASE5_1.md §4 y §7).

Las entradas son ``extra="forbid"``: enviar ``role`` o ``status`` da 422.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.user import UserPublic
from app.services.auth.normalization import (
    PASSWORD_MAX_LENGTH,
    normalize_display_name,
    normalize_email,
    normalize_username,
    validate_password,
)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str
    username: str
    email: str
    password: str

    @field_validator("display_name")
    @classmethod
    def _display_name(cls, value: str) -> str:
        return normalize_display_name(value)

    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalize_email(value)

    @model_validator(mode="after")
    def _password_rules(self) -> RegisterRequest:
        validate_password(self.password, self.username, self.email)
        return self


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return normalize_email(value)


class AuthResponse(BaseModel):
    user: UserPublic
    csrf_token: str
