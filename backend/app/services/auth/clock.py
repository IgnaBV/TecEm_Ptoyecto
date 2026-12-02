"""Reloj inyectable del modulo de autenticacion.

Los tests sustituyen ``now`` (monkeypatch) para simular caducidades.
Siempre se llama como ``clock.now()`` para que el parche tenga efecto.
"""

from __future__ import annotations

from datetime import UTC, datetime


def now() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite devuelve datetimes sin zona horaria: se interpretan como UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
