"""Sesiones anonimas del laboratorio (contrato §3, §6 y §7).

- El token (``secrets.token_urlsafe(32)``) se devuelve una sola vez; en la BD
  solo queda su SHA-256, que se compara con ``hmac.compare_digest``.
- Al crear una sesion se purgan las caducadas (``LAB_SESSION_TTL_DAYS``); si
  aun asi se supera ``LAB_MAX_SESSIONS`` se lanza ``LabCapacityError``.
- Las ejecuciones y el reinicio de una misma sesion se serializan con un
  candado por sesion dentro del proceso (``session_lock``).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
import weakref
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.lab import LabNode, LabSession
from app.services.lab import history_service
from app.services.lab.initial_content import BIENVENIDA_TXT, README_TXT
from app.services.lab.limits import LabLimits, as_utc, utc_now
from app.services.lab.vfs import VirtualFileSystem, to_prompt_path


# ---------------------------------------------------------------------------
# Errores (el endpoint los traduce a HTTP)
# ---------------------------------------------------------------------------
class LabSessionError(Exception):
    code = "lab_error"
    message = "Error del laboratorio"

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class LabTokenMissingError(LabSessionError):
    code = "lab_token_missing"
    message = "Falta la cabecera X-Lab-Token de la sesión del laboratorio."


class LabTokenInvalidError(LabSessionError):
    code = "lab_token_invalid"
    message = "El token no corresponde a esta sesión del laboratorio."


class LabSessionNotFoundError(LabSessionError):
    code = "lab_session_not_found"
    message = "La sesión del laboratorio no existe o ha caducado."


class LabCapacityError(LabSessionError):
    code = "lab_capacity_reached"
    message = "El laboratorio ha alcanzado su capacidad máxima de sesiones. Inténtalo más tarde."


class LabNotAuthenticatedError(LabSessionError):
    code = "not_authenticated"
    message = "Debes iniciar sesión para acceder a este laboratorio personal."


# ---------------------------------------------------------------------------
# Candado por sesion
# ---------------------------------------------------------------------------
class _SessionLock:
    __slots__ = ("lock", "__weakref__")

    def __init__(self) -> None:
        self.lock = threading.Lock()


_locks: weakref.WeakValueDictionary[str, _SessionLock] = weakref.WeakValueDictionary()
_locks_guard = threading.Lock()


@contextmanager
def session_lock(session_id: str) -> Iterator[None]:
    """Serializa las operaciones de escritura de una misma sesion."""
    with _locks_guard:
        holder = _locks.get(session_id)
        if holder is None:
            holder = _SessionLock()
            _locks[session_id] = holder
    with holder.lock:
        yield


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_matches(token: str, token_hash: str) -> bool:
    return hmac.compare_digest(hash_token(token), token_hash)


# ---------------------------------------------------------------------------
# Estado
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SessionState:
    session_id: str
    current_directory: str
    prompt_path: str
    home_directory: str
    created_at: datetime
    last_activity_at: datetime
    node_count: int
    history_count: int


def build_initial_filesystem(db: Session, session_id: str, limits: LabLimits) -> VirtualFileSystem:
    """Crea el entorno inicial (contrato §3) y devuelve el VFS cargado."""
    vfs = VirtualFileSystem.create_root(db, session_id, limits)
    home = vfs.create_directory(vfs.root, "home")
    estudiante = vfs.create_directory(home, "estudiante")
    documentos = vfs.create_directory(estudiante, "documentos")
    vfs.create_file(documentos, "bienvenida.txt", BIENVENIDA_TXT, enforce_size=False)
    vfs.create_directory(estudiante, "descargas")
    vfs.create_file(estudiante, "readme.txt", README_TXT, enforce_size=False)
    return vfs


def purge_expired_sessions(db: Session, limits: LabLimits) -> int:
    """Borra (en cascada) las sesiones ANONIMAS sin actividad desde hace mas del TTL.

    Los laboratorios personales (user_id no nulo) no caducan (Fase 5.1, §2.3).
    """
    cutoff = utc_now() - timedelta(days=limits.session_ttl_days)
    expired = list(
        db.scalars(
            select(LabSession.id).where(
                LabSession.last_activity_at < cutoff, LabSession.user_id.is_(None)
            )
        ).all()
    )
    if not expired:
        return 0
    # Primero se suelta el cwd (FK circular) y despues se borran las sesiones;
    # ON DELETE CASCADE elimina sus nodos y su historial.
    db.execute(
        update(LabSession)
        .where(LabSession.id.in_(expired))
        .values(cwd_node_id=None)
        .execution_options(synchronize_session=False)
    )
    db.execute(
        delete(LabSession)
        .where(LabSession.id.in_(expired))
        .execution_options(synchronize_session=False)
    )
    return len(expired)


# Constructor del entorno inicial: recibe la sesion ya creada y devuelve su VFS cargado.
EnvironmentBuilder = Callable[[Session, str, LabLimits], VirtualFileSystem]
LabKind = Literal["lab", "mission", "challenge"]


def _new_lab_session(
    db: Session,
    limits: LabLimits,
    *,
    token_hash: str,
    user_id: int | None,
    claimed_at: datetime | None = None,
    kind: LabKind = "lab",
    builder: EnvironmentBuilder | None = None,
) -> LabSession:
    now = utc_now()
    lab_session = LabSession(
        id=str(uuid.uuid4()),
        kind=kind,
        token_hash=token_hash,
        cwd_node_id=None,
        user_id=user_id,
        claimed_at=claimed_at,
        created_at=now,
        last_activity_at=now,
        history_seq=0,
    )
    db.add(lab_session)
    db.flush()
    vfs = (builder or build_initial_filesystem)(db, lab_session.id, limits)
    lab_session.cwd_node_id = vfs.home.id
    return lab_session


def create_environment(
    db: Session,
    limits: LabLimits,
    *,
    user_id: int,
    kind: LabKind,
    builder: EnvironmentBuilder | None = None,
) -> LabSession:
    """Crea un entorno del usuario (p. ej. el de un intento de mision) sin hacer commit.

    El token se genera y no se entrega: el acceso es solo por cookie del dueno. El
    llamador hace el commit. ``builder`` construye el sistema de archivos inicial y, por
    defecto, es ``build_initial_filesystem``. El cwd queda en el directorio personal.
    """
    token = secrets.token_urlsafe(32)
    return _new_lab_session(
        db,
        limits,
        token_hash=hash_token(token),
        user_id=user_id,
        kind=kind,
        builder=builder,
    )


def create_session(db: Session, limits: LabLimits) -> tuple[LabSession, str]:
    """Crea una sesion anonima con su entorno inicial. Devuelve ``(sesion, token)``."""
    try:
        purge_expired_sessions(db, limits)
        total = (
            db.scalar(
                select(func.count())
                .select_from(LabSession)
                .where(LabSession.user_id.is_(None))
            )
            or 0
        )
        if total >= limits.max_sessions:
            db.commit()  # conserva la purga
            raise LabCapacityError()
        token = secrets.token_urlsafe(32)
        lab_session = _new_lab_session(db, limits, token_hash=hash_token(token), user_id=None)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return lab_session, token


def create_personal_session(db: Session, limits: LabLimits, user_id: int) -> LabSession:
    """Crea el laboratorio personal de un usuario. Su token no se entrega (acceso por cookie)."""
    try:
        token = secrets.token_urlsafe(32)
        lab_session = _new_lab_session(
            db,
            limits,
            token_hash=hash_token(token),
            user_id=user_id,
            claimed_at=utc_now(),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return lab_session


def is_expired(lab_session: LabSession, limits: LabLimits) -> bool:
    cutoff = utc_now() - timedelta(days=limits.session_ttl_days)
    return as_utc(lab_session.last_activity_at) < cutoff


def find_session(db: Session, session_id: str) -> LabSession | None:
    return db.get(LabSession, session_id) if len(session_id) <= 36 else None


def get_authorized_session(
    db: Session,
    session_id: str,
    token: str | None,
    limits: LabLimits,
    user_id: int | None = None,
) -> LabSession:
    """Autoriza el acceso a una sesion (contrato Fase 5.1 §6 y Fase 6 §1).

    - Personal o entorno de mision (user_id no nulo, kind 'lab' o 'mission'): exige el
      usuario de la cookie (``user_id``). X-Lab-Token se ignora. Sin cookie -> 401; otro
      usuario o archivada -> 404.
    - Anonima: logica de X-Lab-Token de la Fase 4 sin cambios (401, 403 o 404).
    """
    lab_session = find_session(db, session_id)
    if lab_session is not None and lab_session.user_id is not None:
        if lab_session.archived_at is not None:
            raise LabSessionNotFoundError()
        if user_id is None:
            raise LabNotAuthenticatedError()
        if user_id != lab_session.user_id:
            raise LabSessionNotFoundError()
        return lab_session
    if token is None or token == "":
        raise LabTokenMissingError()
    if lab_session is None or lab_session.archived_at is not None or is_expired(lab_session, limits):
        raise LabSessionNotFoundError()
    if not token_matches(token, lab_session.token_hash):
        raise LabTokenInvalidError()
    return lab_session


def load_vfs(db: Session, lab_session: LabSession, limits: LabLimits) -> VirtualFileSystem:
    return VirtualFileSystem.load(db, lab_session.id, limits)


def current_directory(vfs: VirtualFileSystem, lab_session: LabSession) -> str:
    node = vfs.get(lab_session.cwd_node_id) or vfs.home
    return vfs.path_of(node)


def get_state(db: Session, lab_session: LabSession, limits: LabLimits) -> SessionState:
    vfs = load_vfs(db, lab_session, limits)
    cwd_path = current_directory(vfs, lab_session)
    home_path = vfs.path_of(vfs.home)
    return SessionState(
        session_id=lab_session.id,
        current_directory=cwd_path,
        prompt_path=to_prompt_path(cwd_path),
        home_directory=home_path,
        created_at=as_utc(lab_session.created_at),
        last_activity_at=as_utc(lab_session.last_activity_at),
        node_count=vfs.node_count(),
        history_count=history_service.count_history(db, lab_session.id),
    )


def reset_session(
    db: Session,
    session_id: str,
    limits: LabLimits,
    builder: EnvironmentBuilder | None = None,
) -> LabSession:
    """Borra nodos e historial DE ESA SESION, recrea el entorno y vuelve al home.

    ``builder`` reconstruye el entorno inicial (por defecto ``build_initial_filesystem``).
    """
    with session_lock(session_id):
        try:
            lab_session = db.get(LabSession, session_id, populate_existing=True)
            if lab_session is None:
                raise LabSessionNotFoundError()
            lab_session.cwd_node_id = None
            db.flush()
            history_service.clear_history(db, session_id)
            db.execute(
                delete(LabNode)
                .where(LabNode.session_id == session_id)
                .execution_options(synchronize_session=False)
            )
            db.expunge_all()
            lab_session = db.get(LabSession, session_id)
            assert lab_session is not None
            vfs = (builder or build_initial_filesystem)(db, session_id, limits)
            lab_session.cwd_node_id = vfs.home.id
            lab_session.history_seq = 0
            lab_session.last_activity_at = utc_now()
            db.commit()
        except Exception:
            db.rollback()
            raise
    return lab_session


def build_tree(vfs: VirtualFileSystem, node: LabNode) -> dict[str, object]:
    """Arbol del VFS para la API: directorios primero y luego archivos, por nombre.

    Los archivos llevan ``children = None`` y nunca incluyen ``content``.
    """
    children: list[dict[str, object]] | None = None
    if node.is_dir:
        ordered = sorted(vfs.children(node), key=lambda n: (not n.is_dir, n.name))
        children = [build_tree(vfs, child) for child in ordered]
    return {
        "name": node.name,
        "path": vfs.path_of(node),
        "type": node.node_type,
        "size": node.size,
        "created_at": as_utc(node.created_at),
        "modified_at": as_utc(node.modified_at),
        "children": children,
    }


def get_filesystem(
    db: Session, lab_session: LabSession, limits: LabLimits
) -> tuple[str, dict[str, object]]:
    vfs = load_vfs(db, lab_session, limits)
    return current_directory(vfs, lab_session), build_tree(vfs, vfs.root)
