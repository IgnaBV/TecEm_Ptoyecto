"""cd [RUTA]: cambia el directorio actual (sin argumento o con ~ va al home)."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    usage_error,
)
from app.services.lab.vfs import VfsError


def _fail(message: str) -> CommandResult:
    return CommandResult(stderr=f"cd: {message}", exit_code=1, status="invalid_operation")


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if len(operands) > 1:
        return usage_error("cd", "demasiados argumentos")
    if not operands:
        return CommandResult(new_cwd=ctx.vfs.home)
    target = operands[0]
    try:
        node = ctx.vfs.resolve(target, ctx.cwd)
    except VfsError as exc:
        return _fail(f"{target}: {exc.message}")
    if not node.is_dir:
        return _fail(f"{target}: No es un directorio")
    return CommandResult(new_cwd=node)


SPEC = CommandSpec(
    name="cd",
    summary="Cambia el directorio actual",
    usage="cd [RUTA]",
    examples=("cd documentos", "cd ..", "cd ~", "cd /home/estudiante/descargas"),
    notes=(
        "Sin argumentos, o con ~, vuelve al directorio personal (/home/estudiante).",
        "'..' sube un nivel y '.' es el directorio actual.",
        "Las rutas que empiezan por / son absolutas; las demás, relativas al directorio actual.",
    ),
    related_intent=intents.CAMBIAR_DIRECTORIO,
    handler=run,
)
