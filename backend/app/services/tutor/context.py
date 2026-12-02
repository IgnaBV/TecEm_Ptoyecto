"""Contexto de SOLO LECTURA de la sesion autorizada (docs/CONTRACT_PHASE5.md §4).

- Solo se consulta la sesion ya autorizada por el token: todas las consultas
  filtran por su ``session_id``.
- Nunca hace ``commit``, nunca llama al motor de ejecucion y nunca toma el
  candado de sesion. No incluye contenidos de archivos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lab import LabCommandExecution, LabNode, LabSession
from app.services.lab import history_service
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.limits import LabLimits
from app.services.lab.session_service import current_directory, load_vfs
from app.services.lab.vfs import VfsError, VirtualFileSystem, to_prompt_path


@dataclass(frozen=True)
class ContextEntry:
    name: str
    is_dir: bool


@dataclass(frozen=True)
class RecentExecution:
    id: str
    raw_input: str
    command: str | None
    args: tuple[str, ...]
    status: str
    exit_code: int
    stderr: str
    cwd_before: str

    @classmethod
    def from_record(cls, record: LabCommandExecution) -> RecentExecution:
        return cls(
            id=record.id,
            raw_input=record.raw_input,
            command=record.command,
            args=tuple(record.args or ()),
            status=record.status,
            exit_code=record.exit_code,
            stderr=record.stderr or "",
            cwd_before=record.cwd_before,
        )


@dataclass
class TutorContext:
    """Vista acotada de la sesion: directorio actual, sus hijos y ultimas ejecuciones."""

    cwd_path: str
    prompt_path: str
    entries: tuple[ContextEntry, ...]
    recent: tuple[RecentExecution, ...]
    supported_commands: tuple[str, ...]
    max_entries: int
    _vfs: VirtualFileSystem | None = field(default=None, repr=False)
    _cwd: LabNode | None = field(default=None, repr=False)

    # ------------------------------------------------------------------
    # Consultas sobre el VFS (sin modificar nada)
    # ------------------------------------------------------------------
    def _node(self, path: str, base: str | None = None) -> LabNode | None:
        if self._vfs is None or self._cwd is None:
            return None
        start = self._cwd
        try:
            if base is not None and base != self.cwd_path:
                start_node = self._vfs.lookup(base, self._vfs.root)
                if start_node is None or not start_node.is_dir:
                    return None
                start = start_node
            return self._vfs.lookup(path, start)
        except VfsError:
            return None

    def lookup(self, path: str, base: str | None = None) -> tuple[bool, bool]:
        """``(existe, es_directorio)`` de una ruta relativa (al cwd o a ``base``) o absoluta."""
        node = self._node(path, base)
        if node is None:
            return False, False
        return True, node.is_dir

    def resolve_path(self, path: str, base: str | None = None) -> str | None:
        """Ruta absoluta de ``path`` si existe; None si no existe."""
        node = self._node(path, base)
        if node is None or self._vfs is None:
            return None
        return self._vfs.path_of(node)

    def list_dir(self, path: str = ".", base: str | None = None) -> tuple[ContextEntry, ...]:
        """Hijos (como maximo ``max_entries``) del directorio ``path``; vacio si no existe."""
        if path in (".", "") and base in (None, self.cwd_path):
            return self.entries
        node = self._node(path or ".", base)
        if node is None or not node.is_dir or self._vfs is None:
            return ()
        children = self._vfs.children(node)[: self.max_entries]
        return tuple(ContextEntry(name=child.name, is_dir=child.is_dir) for child in children)

    def names(self, *, dirs: bool | None = None) -> list[str]:
        """Nombres del directorio actual, filtrados por tipo si se indica."""
        return [e.name for e in self.entries if dirs is None or e.is_dir == dirs]

    @property
    def last_error(self) -> RecentExecution | None:
        for execution in self.recent:
            if execution.exit_code != 0:
                return execution
        return None


def build_context(
    db: Session,
    lab_session: LabSession,
    limits: LabLimits,
    *,
    max_entries: int,
    history: int,
) -> TutorContext:
    """Construye el contexto leyendo el VFS y el historial de la sesion autorizada."""
    vfs = load_vfs(db, lab_session, limits)
    cwd = vfs.get(lab_session.cwd_node_id) or vfs.home
    cwd_path = current_directory(vfs, lab_session)
    children = vfs.children(cwd)[:max_entries]
    _, records = history_service.list_history(db, lab_session.id, limit=history, offset=0)
    return TutorContext(
        cwd_path=cwd_path,
        prompt_path=to_prompt_path(cwd_path),
        entries=tuple(ContextEntry(name=c.name, is_dir=c.is_dir) for c in children),
        recent=tuple(RecentExecution.from_record(r) for r in records),
        supported_commands=tuple(COMMAND_REGISTRY),
        max_entries=max_entries,
        _vfs=vfs,
        _cwd=cwd,
    )


def find_execution(db: Session, session_id: str, execution_id: str) -> RecentExecution | None:
    """Ejecucion ``execution_id`` SOLO si pertenece a ``session_id`` (si no, None)."""
    record = db.scalars(
        select(LabCommandExecution)
        .where(LabCommandExecution.session_id == session_id)
        .where(LabCommandExecution.id == execution_id)
    ).first()
    return RecentExecution.from_record(record) if record is not None else None
