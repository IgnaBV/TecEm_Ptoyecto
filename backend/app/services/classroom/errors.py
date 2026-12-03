"""Errores del modulo de clases. Cada uno lleva su codigo HTTP y un mensaje en espanol."""

from __future__ import annotations

from typing import Any


class ClassroomError(Exception):
    status_code = 400
    code = "classroom_error"
    message = "No se pudo completar la operación."

    def __init__(self, message: str | None = None, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message
        self.extra = extra or {}


class TeacherRequiredError(ClassroomError):
    status_code = 403
    code = "teacher_required"
    message = "Esta acción requiere una cuenta docente autorizada."


class AdminRequiredError(ClassroomError):
    status_code = 403
    code = "admin_required"
    message = "Esta acción requiere una cuenta de administrador."


class ClassNotFoundError(ClassroomError):
    # 404 tambien cuando la clase existe pero no es tuya: no se revela su existencia.
    status_code = 404
    code = "class_not_found"
    message = "No existe esa clase o no tienes acceso."


class InvalidInviteError(ClassroomError):
    status_code = 404
    code = "invalid_invite"
    message = "El código de invitación no es válido o está desactivado."


class AlreadyMemberError(ClassroomError):
    status_code = 409
    code = "already_member"
    message = "Ya perteneces a esta clase."


class ChallengeNotFoundError(ClassroomError):
    status_code = 404
    code = "challenge_not_found"
    message = "No existe ese reto o no tienes acceso."


class ChallengeClosedError(ClassroomError):
    status_code = 409
    code = "challenge_closed"
    message = "Este reto no está disponible ahora mismo."


class AttemptsExhaustedError(ClassroomError):
    status_code = 409
    code = "attempts_exhausted"
    message = "Ya usaste todos los intentos permitidos para este reto."


class ActiveChallengeAttemptError(ClassroomError):
    status_code = 409
    code = "active_attempt_exists"
    message = "Ya tienes un intento activo de este reto."


class ChallengeAttemptNotFoundError(ClassroomError):
    status_code = 404
    code = "attempt_not_found"
    message = "No existe ese intento."


class ChallengeAttemptNotActiveError(ClassroomError):
    status_code = 409
    code = "attempt_not_active"
    message = "Este intento ya terminó."


class InvalidSpecError(ClassroomError):
    status_code = 422
    code = "invalid_challenge"
    message = "El reto no es válido."


class TeacherRequestError(ClassroomError):
    status_code = 409
    code = "teacher_request_exists"
    message = "Ya enviaste una solicitud de cuenta docente."


class TutorDisabledError(ClassroomError):
    status_code = 403
    code = "tutor_disabled"
    message = "El docente desactivó el tutor en este reto."
