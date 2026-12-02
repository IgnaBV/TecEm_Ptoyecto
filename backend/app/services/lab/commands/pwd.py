"""pwd: muestra la ruta absoluta del directorio actual."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    usage_error,
)


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if operands:
        return usage_error("pwd", "demasiados argumentos")
    return CommandResult(stdout=ctx.vfs.path_of(ctx.cwd))


SPEC = CommandSpec(
    name="pwd",
    summary="Muestra el directorio actual",
    usage="pwd",
    examples=("pwd",),
    notes=("Muestra siempre la ruta absoluta, empezando por /.",),
    related_intent=intents.CONSULTAR_UBICACION,
    handler=run,
)
