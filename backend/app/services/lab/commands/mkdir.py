"""mkdir DIRECTORIO...: crea directorios (el padre debe existir, sin -p)."""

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
        return usage_error("mkdir", "falta un operando")
    outcome = Outcome()
    for operand in operands:
        try:
            if ctx.vfs.lookup(operand, ctx.cwd) is not None:
                outcome.error(f"mkdir: no se puede crear el directorio '{operand}': El archivo ya existe")
                continue
            parent, name = ctx.vfs.resolve_parent(operand, ctx.cwd)
            ctx.vfs.create_directory(parent, name)
            outcome.changed = True
        except VfsError as exc:
            outcome.error(f"mkdir: no se puede crear el directorio '{operand}': {exc.message}")
    return outcome.result()


SPEC = CommandSpec(
    name="mkdir",
    summary="Crea directorios",
    usage="mkdir DIRECTORIO...",
    examples=("mkdir proyectos", "mkdir fotos musica", "mkdir proyectos/web"),
    notes=(
        "El directorio padre debe existir (la opción -p todavía no está disponible).",
        "Da error si ya existe un archivo o directorio con ese nombre.",
        "Los nombres distinguen mayúsculas: Fotos y fotos son directorios distintos.",
    ),
    related_intent=intents.CREAR_DIRECTORIO,
    handler=run,
)
