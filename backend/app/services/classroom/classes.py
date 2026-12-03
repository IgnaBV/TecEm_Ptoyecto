"""Docentes y clases virtuales (Fase 8.1, docs/CONTRACT_PHASE8_X.md §3).

Reglas de acceso:
- Solo ``TEACHER`` o ``ADMIN`` crean clases. Un docente solo gestiona SUS clases.
- Un estudiante ve una clase si es miembro activo. Cualquier otro caso es 404.
- El codigo de invitacion es aleatorio (8 caracteres sin ambiguos) y se puede regenerar.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.classroom import (
    Challenge,
    ClassMembership,
    Classroom,
    TeacherRequest,
)
from app.models.user import User
from app.services.classroom.errors import (
    AdminRequiredError,
    AlreadyMemberError,
    ClassNotFoundError,
    InvalidInviteError,
    TeacherRequestError,
    TeacherRequiredError,
)
from app.services.lab.limits import utc_now

TEACHER_ROLES = frozenset({"TEACHER", "ADMIN"})
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8

ClassRole = Literal["teacher", "student"]


def is_teacher(user: User) -> bool:
    return user.role in TEACHER_ROLES and user.status == "ACTIVE"


def require_teacher(user: User) -> None:
    if not is_teacher(user):
        raise TeacherRequiredError()


def require_admin(user: User) -> None:
    if user.role != "ADMIN" or user.status != "ACTIVE":
        raise AdminRequiredError()


def new_invite_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


# ---------------------------------------------------------------------------
# Solicitudes de cuenta docente
# ---------------------------------------------------------------------------
def request_teacher(db: Session, user: User, message: str) -> TeacherRequest:
    if is_teacher(user):
        raise TeacherRequestError("Tu cuenta ya es docente.")
    existing = db.scalar(select(TeacherRequest).where(TeacherRequest.user_id == user.id))
    if existing is not None:
        if existing.status == "rejected":
            existing.status = "pending"
            existing.message = message
            existing.created_at = utc_now()
            existing.decided_at = None
            existing.decided_by = None
            db.commit()
            return existing
        raise TeacherRequestError()
    request = TeacherRequest(user_id=user.id, status="pending", message=message, created_at=utc_now())
    db.add(request)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise TeacherRequestError() from exc
    return request


def my_teacher_request(db: Session, user_id: int) -> TeacherRequest | None:
    return db.scalar(select(TeacherRequest).where(TeacherRequest.user_id == user_id))


def list_teacher_requests(db: Session, admin: User) -> list[tuple[TeacherRequest, User]]:
    require_admin(admin)
    rows = db.execute(
        select(TeacherRequest, User)
        .join(User, User.id == TeacherRequest.user_id)
        .order_by(TeacherRequest.status != "pending", TeacherRequest.created_at.desc())
    ).all()
    return [(row[0], row[1]) for row in rows]


def decide_teacher_request(db: Session, admin: User, request_id: int, approve: bool) -> TeacherRequest:
    require_admin(admin)
    request = db.get(TeacherRequest, request_id)
    if request is None:
        raise ClassNotFoundError("No existe esa solicitud.")
    user = db.get(User, request.user_id)
    request.status = "approved" if approve else "rejected"
    request.decided_at = utc_now()
    request.decided_by = admin.id
    if approve and user is not None and user.role == "STUDENT":
        user.role = "TEACHER"
        user.updated_at = utc_now()
    db.commit()
    return request


# ---------------------------------------------------------------------------
# Clases
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ClassAccess:
    classroom: Classroom
    role: ClassRole


def create_class(db: Session, teacher: User, name: str, description: str) -> Classroom:
    require_teacher(teacher)
    now = utc_now()
    for _ in range(5):
        classroom = Classroom(
            id=str(uuid.uuid4()),
            teacher_id=teacher.id,
            name=name.strip(),
            description=description.strip(),
            invite_code=new_invite_code(),
            invite_enabled=True,
            adaptive_enabled=False,
            status="active",
            created_at=now,
            updated_at=now,
        )
        db.add(classroom)
        try:
            db.commit()
            return classroom
        except IntegrityError:  # colision del codigo (muy improbable): se reintenta
            db.rollback()
    raise RuntimeError("No se pudo generar un código de invitación único")


def access(db: Session, user: User, class_id: str) -> ClassAccess:
    """Clase visible para ``user`` y su papel en ella. 404 si no tiene acceso."""
    classroom = db.get(Classroom, class_id)
    if classroom is None:
        raise ClassNotFoundError()
    if classroom.teacher_id == user.id and is_teacher(user):
        return ClassAccess(classroom, "teacher")
    if user.role == "ADMIN" and user.status == "ACTIVE":
        return ClassAccess(classroom, "teacher")
    member = db.scalar(
        select(ClassMembership.id).where(
            ClassMembership.class_id == class_id,
            ClassMembership.user_id == user.id,
            ClassMembership.status == "active",
        )
    )
    if member is None or classroom.status != "active":
        raise ClassNotFoundError()
    return ClassAccess(classroom, "student")


def teacher_access(db: Session, user: User, class_id: str) -> Classroom:
    found = access(db, user, class_id)
    if found.role != "teacher":
        raise ClassNotFoundError()
    return found.classroom


@dataclass(frozen=True)
class ClassListItem:
    classroom: Classroom
    role: ClassRole
    teacher_name: str
    members: int
    challenges: int


def _counts(db: Session, class_ids: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    if not class_ids:
        return {}, {}
    members = dict(
        db.execute(
            select(ClassMembership.class_id, func.count())
            .where(ClassMembership.class_id.in_(class_ids), ClassMembership.status == "active")
            .group_by(ClassMembership.class_id)
        ).all()
    )
    challenges = dict(
        db.execute(
            select(Challenge.class_id, func.count())
            .where(Challenge.class_id.in_(class_ids), Challenge.status == "published")
            .group_by(Challenge.class_id)
        ).all()
    )
    return members, challenges


def list_classes(db: Session, user: User) -> list[ClassListItem]:
    """Clases que imparte (docente) y clases en las que esta inscrito."""
    taught: list[Classroom] = []
    if is_teacher(user):
        taught = list(
            db.scalars(
                select(Classroom).where(Classroom.teacher_id == user.id).order_by(Classroom.created_at.desc())
            )
        )
    joined = list(
        db.scalars(
            select(Classroom)
            .join(ClassMembership, ClassMembership.class_id == Classroom.id)
            .where(
                ClassMembership.user_id == user.id,
                ClassMembership.status == "active",
                Classroom.status == "active",
            )
            .order_by(ClassMembership.joined_at.desc())
        )
    )
    ids = [c.id for c in taught + joined]
    members, challenges = _counts(db, ids)
    teacher_ids = {c.teacher_id for c in taught + joined}
    names = dict(db.execute(select(User.id, User.display_name).where(User.id.in_(teacher_ids))).all()) if teacher_ids else {}
    items = [
        ClassListItem(c, "teacher", names.get(c.teacher_id, ""), members.get(c.id, 0), challenges.get(c.id, 0))
        for c in taught
    ]
    items += [
        ClassListItem(c, "student", names.get(c.teacher_id, ""), members.get(c.id, 0), challenges.get(c.id, 0))
        for c in joined
    ]
    return items


def update_class(
    db: Session,
    user: User,
    class_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    invite_enabled: bool | None = None,
    adaptive_enabled: bool | None = None,
    status: str | None = None,
) -> Classroom:
    classroom = teacher_access(db, user, class_id)
    if name is not None:
        classroom.name = name.strip()
    if description is not None:
        classroom.description = description.strip()
    if invite_enabled is not None:
        classroom.invite_enabled = invite_enabled
    if adaptive_enabled is not None:
        classroom.adaptive_enabled = adaptive_enabled
    if status is not None:
        classroom.status = status
    classroom.updated_at = utc_now()
    db.commit()
    return classroom


def regenerate_code(db: Session, user: User, class_id: str) -> Classroom:
    classroom = teacher_access(db, user, class_id)
    for _ in range(5):
        classroom.invite_code = new_invite_code()
        classroom.updated_at = utc_now()
        try:
            db.commit()
            return classroom
        except IntegrityError:
            db.rollback()
            classroom = teacher_access(db, user, class_id)
    raise RuntimeError("No se pudo generar un código de invitación único")


def join(db: Session, user: User, code: str) -> Classroom:
    """Inscribe a ``user`` con un codigo. El docente de la clase no puede inscribirse en ella."""
    normalized = normalize_code(code)
    if len(normalized) != CODE_LENGTH:
        raise InvalidInviteError()
    classroom = db.scalar(select(Classroom).where(Classroom.invite_code == normalized))
    if classroom is None or not classroom.invite_enabled or classroom.status != "active":
        raise InvalidInviteError()
    if classroom.teacher_id == user.id:
        raise AlreadyMemberError("Eres el docente de esta clase.")
    membership = db.scalar(
        select(ClassMembership).where(
            ClassMembership.class_id == classroom.id, ClassMembership.user_id == user.id
        )
    )
    if membership is not None and membership.status == "active":
        raise AlreadyMemberError()
    if membership is not None:
        membership.status = "active"
        membership.joined_at = utc_now()
    else:
        db.add(
            ClassMembership(class_id=classroom.id, user_id=user.id, status="active", joined_at=utc_now())
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AlreadyMemberError() from exc
    return classroom


def leave(db: Session, user: User, class_id: str) -> None:
    found = access(db, user, class_id)
    if found.role != "student":
        raise ClassNotFoundError()
    db.execute(
        update(ClassMembership)
        .where(ClassMembership.class_id == class_id, ClassMembership.user_id == user.id)
        .values(status="removed")
    )
    db.commit()


def remove_member(db: Session, teacher: User, class_id: str, username: str) -> None:
    teacher_access(db, teacher, class_id)
    user_id = db.scalar(select(User.id).where(User.username == username))
    result = db.execute(
        update(ClassMembership)
        .where(
            ClassMembership.class_id == class_id,
            ClassMembership.user_id == user_id,
            ClassMembership.status == "active",
        )
        .values(status="removed")
    )
    if result.rowcount != 1:
        db.rollback()
        raise ClassNotFoundError("Ese estudiante no está en la clase.")
    db.commit()


def member_ids(db: Session, class_id: str) -> list[int]:
    return list(
        db.scalars(
            select(ClassMembership.user_id).where(
                ClassMembership.class_id == class_id, ClassMembership.status == "active"
            )
        )
    )
