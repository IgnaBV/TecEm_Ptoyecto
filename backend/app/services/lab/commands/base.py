"""Tipos comunes de los comandos simulados."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

from app.models.lab import LabNode
from app.services.lab.vfs import VirtualFileSystem

CommandStatus = Literal[
    "success", "syntax_error", "unsupported", "unknown_command", "invalid_operation"
]


@dataclass
class CommandContext:
    name: str
    vfs: VirtualFileSystem
    cwd: LabNode
    registry: Mapping[str, CommandSpec]
    options: tuple[str, ...] = ()


@dataclass
class CommandResult:
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    status: CommandStatus = "success"
    new_cwd: LabNode | None = None
    filesystem_changed: bool = False
    clear_terminal: bool = False


CommandHandler = Callable[[CommandContext, list[str]], CommandResult]


@dataclass(frozen=True)
class CommandSpec:
    name: str
    summary: str
    usage: str
    examples: tuple[str, ...]
    notes: tuple[str, ...]
    related_intent: str | None
    handler: CommandHandler = field(repr=False)


def usage_error(name: str, message: str) -> CommandResult:
    """Error de uso (argumentos faltantes o sobrantes): syntax_error, exit 2."""
    return CommandResult(
        stderr=f"{name}: {message}\nPrueba 'help {name}' para más información.",
        exit_code=2,
        status="syntax_error",
    )


class Outcome:
    """Acumula la salida de comandos que procesan varios operandos (estilo GNU)."""

    def __init__(self) -> None:
        self.out: list[str] = []
        self.err: list[str] = []
        self.changed = False

    def error(self, line: str) -> None:
        self.err.append(line)

    def result(self, *, separator: str = "\n") -> CommandResult:
        failed = bool(self.err)
        return CommandResult(
            stdout=separator.join(self.out),
            stderr="\n".join(self.err),
            exit_code=1 if failed else 0,
            status="invalid_operation" if failed else "success",
            filesystem_changed=self.changed,
        )


def join_display(directory_operand: str, name: str) -> str:
    """Ruta mostrada para ``DESTINO/nombre`` cuando DESTINO es un directorio."""
    base = directory_operand.rstrip("/")
    if not base and directory_operand.startswith("/"):
        return "/" + name
    return f"{base}/{name}"
