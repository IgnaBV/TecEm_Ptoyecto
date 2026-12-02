"""Esquemas de usuario (docs/CONTRACT_PHASE5_1.md §7). Nunca exponen password_hash."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.models.user import User
from app.services.auth.clock import as_utc
from app.services.auth.normalization import normalize_display_name


class UserPublic(BaseModel):
    id: int
    username: str
    email: str
    display_name: str
    role: str
    status: str
    created_at: datetime
    last_login_at: datetime | None


def to_user_public(user: User) -> UserPublic:
    return UserPublic(
        id=user.id,
        username=user.username,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        status=user.status,
        created_at=as_utc(user.created_at),
        last_login_at=as_utc(user.last_login_at) if user.last_login_at else None,
    )


class UpdateProfileRequest(BaseModel):
    """Solo el nombre visible es editable; cualquier otro campo (p. ej. role) da 422."""

    model_config = ConfigDict(extra="forbid")

    display_name: str

    @field_validator("display_name")
    @classmethod
    def _normalize_display_name(cls, value: str) -> str:
        return normalize_display_name(value)
