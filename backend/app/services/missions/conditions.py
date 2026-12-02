"""Condiciones declarativas de los objetivos de mision (docs/CONTRACT_PHASE6.md §3.1).

Son datos inmutables: no hay eval, ni expresiones, ni codigo en el catalogo. Cada tipo
tiene un ``kind`` cerrado. La evaluacion contra el estado del laboratorio se anadira
en otro modulo; aqui solo se validan los parametros.
"""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from typing import ClassVar, Literal

from app.services.lab.commands import COMMAND_REGISTRY

NodeType = Literal["file", "directory"]
ArgStyle = Literal["absolute", "parent"]

_NODE_TYPES: tuple[str | None, ...] = (None, "file", "directory")
_ARG_STYLES: tuple[str | None, ...] = (None, "absolute", "parent")


def _check_path(path: str, field_name: str = "path") -> None:
    """La ruta debe ser absoluta y normalizada (sin '.', '..', barras dobles ni final '/')."""
    if not path.startswith("/") or posixpath.normpath(path) != path:
        raise ValueError(f"{field_name} debe ser una ruta absoluta normalizada: {path!r}")


def _check_command(command: str) -> None:
    if command not in COMMAND_REGISTRY:
        raise ValueError(f"comando desconocido en una condición: {command!r}")


@dataclass(frozen=True)
class PathExists:
    """Existe un nodo en ``path`` (y, si se indica, de ese tipo)."""

    kind: ClassVar[str] = "path_exists"
    path: str
    node_type: NodeType | None = None

    def __post_init__(self) -> None:
        _check_path(self.path)
        if self.node_type not in _NODE_TYPES:
            raise ValueError(f"node_type no válido: {self.node_type!r}")


@dataclass(frozen=True)
class PathAbsent:
    """No existe ningun nodo en ``path``."""

    kind: ClassVar[str] = "path_absent"
    path: str

    def __post_init__(self) -> None:
        _check_path(self.path)


@dataclass(frozen=True)
class FileContentEquals:
    """El archivo ``path`` existe y su contenido es exactamente ``content``."""

    kind: ClassVar[str] = "file_content_equals"
    path: str
    content: str

    def __post_init__(self) -> None:
        _check_path(self.path)


@dataclass(frozen=True)
class CwdIs:
    """El directorio actual es ``path``."""

    kind: ClassVar[str] = "cwd_is"
    path: str

    def __post_init__(self) -> None:
        _check_path(self.path)


@dataclass(frozen=True)
class CommandSucceeded:
    """Alguna ejecucion con exito de ``command`` cumple los filtros opcionales."""

    kind: ClassVar[str] = "command_succeeded"
    command: str
    target: str | None = None
    arg_style: ArgStyle | None = None

    def __post_init__(self) -> None:
        _check_command(self.command)
        if self.target is not None:
            _check_path(self.target, "target")
        if self.arg_style not in _ARG_STYLES:
            raise ValueError(f"arg_style no válido: {self.arg_style!r}")


@dataclass(frozen=True)
class Visited:
    """Alguna ejecucion con exito dejo el directorio actual en ``path``."""

    kind: ClassVar[str] = "visited"
    path: str

    def __post_init__(self) -> None:
        _check_path(self.path)


Condition = PathExists | PathAbsent | FileContentEquals | CwdIs | CommandSucceeded | Visited
