"""Limites del laboratorio y utilidades de tiempo compartidas."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import Settings

HOME_PATH = "/home/estudiante"
PROTECTED_PATHS = frozenset({"/", "/home", HOME_PATH})


@dataclass(frozen=True)
class LabLimits:
    max_command_length: int = 500
    max_path_length: int = 1024
    max_args: int = 32
    max_file_size: int = 65536
    max_nodes: int = 500
    max_depth: int = 16
    max_history: int = 1000
    max_sessions: int = 1000
    session_ttl_days: int = 30

    @classmethod
    def from_settings(cls, settings: Settings) -> LabLimits:
        return cls(
            max_command_length=settings.LAB_MAX_COMMAND_LENGTH,
            max_path_length=settings.LAB_MAX_PATH_LENGTH,
            max_args=settings.LAB_MAX_ARGS,
            max_file_size=settings.LAB_MAX_FILE_SIZE,
            max_nodes=settings.LAB_MAX_NODES,
            max_depth=settings.LAB_MAX_DEPTH,
            max_history=settings.LAB_MAX_HISTORY,
            max_sessions=settings.LAB_MAX_SESSIONS,
            session_ttl_days=settings.LAB_SESSION_TTL_DAYS,
        )


def utc_now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite devuelve datetimes sin zona: se interpretan como UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
