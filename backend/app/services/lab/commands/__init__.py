"""Registro explicito de los comandos del laboratorio (contrato §6).

El orden del diccionario es el del contrato y el que muestran ``help`` y
``GET /lab/commands``. Ningun comando ejecuta nada fuera del VFS.
"""

from types import MappingProxyType

from app.services.lab.commands import cat, cd, clear, cp, help, ls, mkdir, mv, pwd, rm, rmdir, touch
from app.services.lab.commands.base import (
    CommandContext,
    CommandHandler,
    CommandResult,
    CommandSpec,
)

_SPECS: tuple[CommandSpec, ...] = (
    mkdir.SPEC,
    touch.SPEC,
    ls.SPEC,
    cd.SPEC,
    pwd.SPEC,
    rm.SPEC,
    rmdir.SPEC,
    cp.SPEC,
    mv.SPEC,
    cat.SPEC,
    clear.SPEC,
    help.SPEC,
)

COMMAND_REGISTRY: MappingProxyType[str, CommandSpec] = MappingProxyType(
    {spec.name: spec for spec in _SPECS}
)

__all__ = [
    "COMMAND_REGISTRY",
    "CommandContext",
    "CommandHandler",
    "CommandResult",
    "CommandSpec",
]
