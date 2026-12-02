"""touch ARCHIVO...: crea archivos vacios o actualiza su fecha."""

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
        return usage_error("touch", "falta un operando de archivo")
    outcome = Outcome()
    for operand in operands:
        prefix = f"touch: no se puede efectuar 'touch' sobre '{operand}'"
        try:
            existing = ctx.vfs.lookup(operand, ctx.cwd)
            if existing is not None:
                ctx.vfs.touch(existing)  # archivo o directorio: solo la fecha
                outcome.changed = True
                continue
            if operand.endswith("/"):
                outcome.error(f"{prefix}: No es un directorio")
                continue
            parent, name = ctx.vfs.resolve_parent(operand, ctx.cwd)
            ctx.vfs.create_file(parent, name)
            outcome.changed = True
        except VfsError as exc:
            outcome.error(f"{prefix}: {exc.message}")
    return outcome.result()


SPEC = CommandSpec(
    name="touch",
    summary="Crea archivos vacíos o actualiza su fecha",
    usage="touch ARCHIVO...",
    examples=("touch notas.txt", "touch a.txt b.txt", 'touch "mi archivo.txt"'),
    notes=(
        "Si el archivo no existe, crea uno vacío.",
        "Si ya existe (archivo o directorio), solo actualiza su fecha de modificación.",
        "Para nombres con espacios usa comillas.",
    ),
    related_intent=intents.CREAR_ARCHIVO,
    handler=run,
)
