"""rm ARCHIVO...: elimina archivos (no hay -r; los directorios dan error)."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    Outcome,
    usage_error,
)
from app.services.lab.vfs import VfsError


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return usage_error("rm", "falta un operando")
    outcome = Outcome()
    for operand in operands:
        prefix = f"rm: no se puede borrar '{operand}'"
        try:
            node = ctx.vfs.resolve(operand, ctx.cwd)
            if ctx.vfs.is_protected(node):
                outcome.error(
                    f"{prefix}: Operación no permitida: es un directorio protegido del laboratorio"
                )
                continue
            if node.is_dir:
                outcome.error(f"{prefix}: Es un directorio")
                continue
            ctx.vfs.remove(node)
            outcome.changed = True
        except VfsError as exc:
            outcome.error(f"{prefix}: {exc.message}")
    return outcome.result()


SPEC = CommandSpec(
    name="rm",
    summary="Elimina archivos",
    usage="rm ARCHIVO...",
    examples=("rm notas.txt", "rm a.txt b.txt"),
    notes=(
        "No hay papelera: lo que borras desaparece del laboratorio.",
        "Solo borra archivos; la opción -r para directorios todavía no está disponible.",
        "/, /home y /home/estudiante están protegidos.",
    ),
    related_intent=intents.ELIMINAR_ARCHIVO,
    handler=run,
)
