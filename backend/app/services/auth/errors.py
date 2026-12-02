"""Errores de autenticacion. Cada uno lleva su estado HTTP y su codigo (§7)."""

from __future__ import annotations


class AuthError(Exception):
    status_code = 500
    code = "auth_error"
    message = "Error de autenticación."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class UsernameTakenError(AuthError):
    status_code = 409
    code = "username_taken"
    message = "Ese nombre de usuario ya está en uso."


class EmailTakenError(AuthError):
    status_code = 409
    code = "email_taken"
    message = "Ese correo ya tiene una cuenta."


class InvalidCredentialsError(AuthError):
    status_code = 401
    code = "invalid_credentials"
    message = "Correo o contraseña incorrectos."


class AccountDisabledError(AuthError):
    status_code = 403
    code = "account_disabled"
    message = "Tu cuenta está desactivada."


class NotAuthenticatedError(AuthError):
    status_code = 401
    code = "not_authenticated"
    message = "Debes iniciar sesión para continuar."


class CsrfFailedError(AuthError):
    status_code = 403
    code = "csrf_failed"
    message = "La petición no es válida. Recarga la página e inténtalo de nuevo."


class RateLimitedError(AuthError):
    status_code = 429
    code = "auth_rate_limited"
    message = "Has hecho demasiados intentos. Espera un momento e inténtalo de nuevo."
