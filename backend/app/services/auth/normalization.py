"""Normalizacion y validacion de usuario, correo, nombre visible y contrasena (§2.1 y §4).

Las funciones lanzan ``ValueError`` con un mensaje en espanol; los esquemas
Pydantic lo convierten en 422.
"""

from __future__ import annotations

import re
import unicodedata

USERNAME_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9._-]{1,28})[a-z0-9]")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
EMAIL_MAX_LENGTH = 254
DISPLAY_NAME_MAX_LENGTH = 60
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def _fold(raw: str) -> str:
    return unicodedata.normalize("NFKC", raw).strip().lower()


def normalize_username(raw: str) -> str:
    value = _fold(raw)
    if not USERNAME_PATTERN.fullmatch(value):
        raise ValueError(
            "El nombre de usuario debe tener de 3 a 30 caracteres: letras, números, "
            "punto, guion o guion bajo, y empezar y terminar por letra o número."
        )
    return value


def normalize_email(raw: str) -> str:
    value = _fold(raw)
    if len(value) > EMAIL_MAX_LENGTH or not EMAIL_PATTERN.fullmatch(value):
        raise ValueError("Introduce un correo electrónico válido.")
    return value


def normalize_display_name(raw: str) -> str:
    value = " ".join(raw.split())
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise ValueError("El nombre no puede contener caracteres de control.")
    if not 1 <= len(value) <= DISPLAY_NAME_MAX_LENGTH:
        raise ValueError(f"El nombre debe tener entre 1 y {DISPLAY_NAME_MAX_LENGTH} caracteres.")
    return value


def validate_password(password: str, username: str, email: str) -> str:
    """Longitud por puntos de código; admite espacios y Unicode (frases de contrasena)."""
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError(
            f"La contraseña debe tener entre {PASSWORD_MIN_LENGTH} y {PASSWORD_MAX_LENGTH} caracteres."
        )
    if password.casefold() in {username.casefold(), email.casefold()}:
        raise ValueError("La contraseña no puede ser igual al nombre de usuario ni al correo.")
    return password
