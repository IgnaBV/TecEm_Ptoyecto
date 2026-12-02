"""Sistema de archivos virtual sobre SQLAlchemy (docs/CONTRACT_PHASE4.md §2-§4).

Cada instancia trabaja sobre los nodos de UNA sesion: todas las consultas
filtran por ``session_id``, asi que ninguna ruta puede alcanzar nodos de otra
sesion. Al cargarse lee todos los nodos de la sesion (como maximo
``LAB_MAX_NODES`` + 1) y mantiene un indice en memoria ``padre -> {nombre: nodo}``;
las mutaciones se aplican a la vez al ORM y al indice. El commit lo hace quien
orquesta (engine o session_service), dentro de una unica transaccion.

Nunca se accede al sistema de archivos del anfitrion: las rutas son cadenas
que solo se resuelven contra este arbol.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import datetime
from enum import Enum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lab import LabNode
from app.services.lab.limits import HOME_PATH, PROTECTED_PATHS, LabLimits, utc_now
from app.services.lab.parser import has_control_chars

MAX_NAME_LENGTH = 255


class VfsErrorKind(str, Enum):
    NOT_FOUND = "not_found"
    NOT_A_DIRECTORY = "not_a_directory"
    IS_A_DIRECTORY = "is_a_directory"
    ALREADY_EXISTS = "already_exists"
    PROTECTED = "protected"
    INVALID_NAME = "invalid_name"
    NAME_TOO_LONG = "name_too_long"
    PATH_TOO_LONG = "path_too_long"
    NODE_LIMIT = "node_limit"
    DEPTH_LIMIT = "depth_limit"
    FILE_TOO_LARGE = "file_too_large"
    INTO_ITSELF = "into_itself"


class VfsError(Exception):
    """Error de una operacion del VFS con mensaje en espanol, estilo GNU."""

    def __init__(self, kind: VfsErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


class VirtualFileSystem:
    def __init__(self, db: Session, session_id: str, limits: LabLimits) -> None:
        self.db = db
        self.session_id = session_id
        self.limits = limits
        self._nodes: dict[str, LabNode] = {}
        self._children: dict[str | None, dict[str, LabNode]] = {}
        self._root: LabNode | None = None

    # ------------------------------------------------------------------
    # Construccion
    # ------------------------------------------------------------------
    @classmethod
    def load(cls, db: Session, session_id: str, limits: LabLimits) -> VirtualFileSystem:
        vfs = cls(db, session_id, limits)
        nodes = db.scalars(select(LabNode).where(LabNode.session_id == session_id)).all()
        for node in nodes:
            vfs._index(node)
        if vfs._root is None:
            raise RuntimeError("La sesion del laboratorio no tiene raiz")
        return vfs

    @classmethod
    def create_root(cls, db: Session, session_id: str, limits: LabLimits) -> VirtualFileSystem:
        """VFS vacio con solo la raiz "/" (lo usa session_service)."""
        vfs = cls(db, session_id, limits)
        now = utc_now()
        root = LabNode(
            id=str(uuid.uuid4()),
            session_id=session_id,
            parent_id=None,
            name="/",
            node_type="directory",
            content=None,
            size=0,
            created_at=now,
            modified_at=now,
        )
        db.add(root)
        db.flush()
        vfs._index(root)
        return vfs

    def _index(self, node: LabNode) -> None:
        self._nodes[node.id] = node
        if node.parent_id is None:
            self._root = node
        else:
            self._children.setdefault(node.parent_id, {})[node.name] = node

    def _unindex(self, node: LabNode) -> None:
        self._nodes.pop(node.id, None)
        siblings = self._children.get(node.parent_id)
        if siblings is not None and siblings.get(node.name) is node:
            del siblings[node.name]

    # ------------------------------------------------------------------
    # Consultas
    # ------------------------------------------------------------------
    @property
    def root(self) -> LabNode:
        assert self._root is not None
        return self._root

    @property
    def home(self) -> LabNode:
        node = self.lookup(HOME_PATH, self.root)
        if node is None or not node.is_dir:
            raise RuntimeError("El laboratorio no tiene directorio home")
        return node

    def node_count(self) -> int:
        """Nodos de la sesion sin contar la raiz (el entorno inicial tiene 6)."""
        return len(self._nodes) - 1

    def get(self, node_id: str | None) -> LabNode | None:
        if node_id is None:
            return None
        return self._nodes.get(node_id)

    def parent_of(self, node: LabNode) -> LabNode | None:
        return self._nodes.get(node.parent_id) if node.parent_id else None

    def child(self, directory: LabNode, name: str) -> LabNode | None:
        return self._children.get(directory.id, {}).get(name)

    def children(self, directory: LabNode) -> list[LabNode]:
        """Hijos ordenados por nombre (orden de codigo)."""
        return sorted(self._children.get(directory.id, {}).values(), key=lambda n: n.name)

    def iter_subtree(self, node: LabNode) -> Iterator[LabNode]:
        yield node
        for child in self._children.get(node.id, {}).values():
            yield from self.iter_subtree(child)

    def path_of(self, node: LabNode) -> str:
        parts: list[str] = []
        current: LabNode | None = node
        while current is not None and current.parent_id is not None:
            parts.append(current.name)
            current = self._nodes.get(current.parent_id)
        return "/" + "/".join(reversed(parts))

    def prompt_path(self, node: LabNode) -> str:
        return to_prompt_path(self.path_of(node))

    def depth_of(self, node: LabNode) -> int:
        depth = 0
        current = node
        while current.parent_id is not None:
            depth += 1
            current = self._nodes[current.parent_id]
        return depth

    def height_of(self, node: LabNode) -> int:
        kids = self._children.get(node.id, {})
        if not kids:
            return 0
        return 1 + max(self.height_of(child) for child in kids.values())

    def is_protected(self, node: LabNode) -> bool:
        return self.path_of(node) in PROTECTED_PATHS

    def is_same_or_ancestor(self, ancestor: LabNode, node: LabNode) -> bool:
        current: LabNode | None = node
        while current is not None:
            if current.id == ancestor.id:
                return True
            current = self._nodes.get(current.parent_id) if current.parent_id else None
        return False

    # ------------------------------------------------------------------
    # Resolucion de rutas (solo contra este arbol)
    # ------------------------------------------------------------------
    def _split(self, path: str, cwd: LabNode) -> tuple[LabNode, list[str], bool]:
        if len(path) > self.limits.max_path_length:
            raise VfsError(VfsErrorKind.PATH_TOO_LONG, "Nombre de archivo demasiado largo")
        if path == "":
            raise VfsError(VfsErrorKind.NOT_FOUND, "No existe el archivo o el directorio")
        if has_control_chars(path):
            raise VfsError(VfsErrorKind.INVALID_NAME, "Nombre de archivo no válido")
        if path == "~" or path.startswith("~/"):
            start, rest = self.home, path[1:]
        elif path.startswith("/"):
            start, rest = self.root, path
        else:
            start, rest = cwd, path
        parts = [part for part in rest.split("/") if part]
        trailing_slash = rest.endswith("/")
        return start, parts, trailing_slash

    def _walk(self, start: LabNode, parts: list[str]) -> LabNode | None:
        """Recorre ``parts``; None si falta el ultimo componente."""
        current = start
        for index, part in enumerate(parts):
            if not current.is_dir:
                raise VfsError(VfsErrorKind.NOT_A_DIRECTORY, "No es un directorio")
            if part == ".":
                continue
            if part == "..":
                parent = self.parent_of(current)
                current = parent if parent is not None else current  # .. en / se queda en /
                continue
            found = self.child(current, part)
            if found is None:
                if index == len(parts) - 1:
                    return None
                raise VfsError(VfsErrorKind.NOT_FOUND, "No existe el archivo o el directorio")
            current = found
        return current

    def lookup(self, path: str, cwd: LabNode) -> LabNode | None:
        """Nodo de ``path`` o None si solo falta el ultimo componente.

        Lanza VfsError si falta un directorio intermedio, si un intermedio es
        un archivo o si la ruta no es valida.
        """
        start, parts, trailing_slash = self._split(path, cwd)
        node = self._walk(start, parts)
        if node is not None and trailing_slash and not node.is_dir:
            raise VfsError(VfsErrorKind.NOT_A_DIRECTORY, "No es un directorio")
        return node

    def resolve(self, path: str, cwd: LabNode) -> LabNode:
        node = self.lookup(path, cwd)
        if node is None:
            raise VfsError(VfsErrorKind.NOT_FOUND, "No existe el archivo o el directorio")
        return node

    def resolve_parent(self, path: str, cwd: LabNode) -> tuple[LabNode, str]:
        """Directorio padre (debe existir) y nombre final de ``path``."""
        start, parts, _ = self._split(path, cwd)
        if not parts:
            raise VfsError(VfsErrorKind.ALREADY_EXISTS, "El archivo ya existe")
        parent = self._walk(start, parts[:-1]) if parts[:-1] else start
        if parent is None:
            raise VfsError(VfsErrorKind.NOT_FOUND, "No existe el archivo o el directorio")
        if not parent.is_dir:
            raise VfsError(VfsErrorKind.NOT_A_DIRECTORY, "No es un directorio")
        return parent, parts[-1]

    # ------------------------------------------------------------------
    # Validaciones y limites
    # ------------------------------------------------------------------
    @staticmethod
    def validate_name(name: str) -> None:
        if name in ("", ".", "..") or "/" in name or has_control_chars(name):
            raise VfsError(VfsErrorKind.INVALID_NAME, "Nombre de archivo no válido")
        if len(name) > MAX_NAME_LENGTH:
            raise VfsError(VfsErrorKind.NAME_TOO_LONG, "Nombre de archivo demasiado largo")

    def _check_new_node(self, parent: LabNode, name: str) -> None:
        if not parent.is_dir:
            raise VfsError(VfsErrorKind.NOT_A_DIRECTORY, "No es un directorio")
        self.validate_name(name)
        if self.child(parent, name) is not None:
            raise VfsError(VfsErrorKind.ALREADY_EXISTS, "El archivo ya existe")
        if self.node_count() + 1 > self.limits.max_nodes:
            raise VfsError(
                VfsErrorKind.NODE_LIMIT,
                f"Se alcanzó el límite de {self.limits.max_nodes} archivos y directorios del laboratorio",
            )
        if self.depth_of(parent) + 1 > self.limits.max_depth:
            raise VfsError(
                VfsErrorKind.DEPTH_LIMIT,
                f"Se alcanzó la profundidad máxima de {self.limits.max_depth} niveles",
            )

    def _check_size(self, content: str) -> int:
        size = len(content.encode("utf-8"))
        if size > self.limits.max_file_size:
            raise VfsError(
                VfsErrorKind.FILE_TOO_LARGE,
                f"El archivo supera el tamaño máximo de {self.limits.max_file_size} bytes",
            )
        return size

    def _check_not_protected(self, node: LabNode) -> None:
        if self.is_protected(node):
            raise VfsError(
                VfsErrorKind.PROTECTED,
                "Operación no permitida: es un directorio protegido del laboratorio",
            )

    def _touch_dir(self, directory: LabNode | None, now: datetime) -> None:
        if directory is not None:
            directory.modified_at = now

    # ------------------------------------------------------------------
    # Mutaciones
    # ------------------------------------------------------------------
    def _new_node(
        self, parent: LabNode, name: str, node_type: str, content: str | None, *, enforce_size: bool = True
    ) -> LabNode:
        self._check_new_node(parent, name)
        if content is None:
            size = 0
        elif enforce_size:
            size = self._check_size(content)
        else:
            size = len(content.encode("utf-8"))
        now = utc_now()
        node = LabNode(
            id=str(uuid.uuid4()),
            session_id=self.session_id,
            parent_id=parent.id,
            name=name,
            node_type=node_type,
            content=content,
            size=size,
            created_at=now,
            modified_at=now,
        )
        self.db.add(node)
        self.db.flush()
        self._index(node)
        self._touch_dir(parent, now)
        return node

    def create_directory(self, parent: LabNode, name: str) -> LabNode:
        return self._new_node(parent, name, "directory", None)

    def create_file(
        self, parent: LabNode, name: str, content: str = "", *, enforce_size: bool = True
    ) -> LabNode:
        """``enforce_size=False`` solo lo usa el entorno inicial (textos fijos del sistema)."""
        return self._new_node(parent, name, "file", content, enforce_size=enforce_size)

    def read(self, node: LabNode) -> str:
        if node.is_dir:
            raise VfsError(VfsErrorKind.IS_A_DIRECTORY, "Es un directorio")
        return node.content or ""

    def write(self, node: LabNode, content: str) -> None:
        if node.is_dir:
            raise VfsError(VfsErrorKind.IS_A_DIRECTORY, "Es un directorio")
        node.size = self._check_size(content)
        node.content = content
        node.modified_at = utc_now()

    def touch(self, node: LabNode) -> None:
        node.modified_at = utc_now()

    def remove(self, node: LabNode) -> None:
        """Elimina un archivo o un directorio vacio (los protegidos, nunca)."""
        self._check_not_protected(node)
        if node.is_dir and self._children.get(node.id):
            raise VfsError(VfsErrorKind.IS_A_DIRECTORY, "Es un directorio")
        parent = self.parent_of(node)
        self._unindex(node)
        self._children.pop(node.id, None)
        self.db.delete(node)
        self.db.flush()
        self._touch_dir(parent, utc_now())

    def copy_file(self, source: LabNode, parent: LabNode, name: str) -> LabNode:
        """Copia un archivo a ``parent/name``; si existe un archivo, lo sobrescribe."""
        if source.is_dir:
            raise VfsError(VfsErrorKind.IS_A_DIRECTORY, "Es un directorio")
        existing = self.child(parent, name) if parent.is_dir else None
        if existing is not None:
            if existing.is_dir:
                raise VfsError(VfsErrorKind.IS_A_DIRECTORY, "Es un directorio")
            if existing.id != source.id:
                self.write(existing, source.content or "")
            return existing
        return self.create_file(parent, name, source.content or "")

    def check_move(self, node: LabNode, new_parent: LabNode, new_name: str) -> None:
        """Valida un movimiento sin modificar nada (salvo la existencia del destino)."""
        self._check_not_protected(node)
        if not new_parent.is_dir:
            raise VfsError(VfsErrorKind.NOT_A_DIRECTORY, "No es un directorio")
        if node.is_dir and self.is_same_or_ancestor(node, new_parent):
            raise VfsError(
                VfsErrorKind.INTO_ITSELF,
                "no se puede mover un directorio a un subdirectorio de sí mismo",
            )
        self.validate_name(new_name)
        if self.depth_of(new_parent) + 1 + self.height_of(node) > self.limits.max_depth:
            raise VfsError(
                VfsErrorKind.DEPTH_LIMIT,
                f"Se alcanzó la profundidad máxima de {self.limits.max_depth} niveles",
            )

    def move(self, node: LabNode, new_parent: LabNode, new_name: str) -> LabNode:
        """Mueve o renombra ``node``. El destino ``new_parent/new_name`` no debe existir."""
        self.check_move(node, new_parent, new_name)
        existing = self.child(new_parent, new_name)
        if existing is not None and existing.id != node.id:
            raise VfsError(VfsErrorKind.ALREADY_EXISTS, "El archivo ya existe")
        if existing is not None:
            return node  # mismo nodo y mismo nombre: nada que hacer
        old_parent = self.parent_of(node)
        self._unindex(node)
        node.parent_id = new_parent.id
        node.name = new_name
        self._index(node)
        self.db.flush()
        now = utc_now()
        self._touch_dir(old_parent, now)
        self._touch_dir(new_parent, now)
        return node

    def rename(self, node: LabNode, new_name: str) -> LabNode:
        parent = self.parent_of(node)
        if parent is None:
            self._check_not_protected(node)
            raise VfsError(VfsErrorKind.PROTECTED, "Operación no permitida")
        return self.move(node, parent, new_name)


def to_prompt_path(path: str) -> str:
    if path == HOME_PATH:
        return "~"
    if path.startswith(HOME_PATH + "/"):
        return "~" + path[len(HOME_PATH) :]
    return path
