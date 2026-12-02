"""clear: limpia la pantalla de la terminal (solo se registra en el historial)."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    usage_error,
)


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if operands:
        return usage_error("clear", "demasiados argumentos")
    return CommandResult(clear_terminal=True)


SPEC = CommandSpec(
    name="clear",
    summary="Limpia la pantalla de la terminal",
    usage="clear",
    examples=("clear",),
    notes=(
        "No borra archivos ni el historial de comandos.",
        "Atajo de teclado: Ctrl+L.",
    ),
    related_intent=intents.LIMPIAR_TERMINAL,
    handler=run,
)
