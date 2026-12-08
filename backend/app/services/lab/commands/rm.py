"""Borrado de archivos y, con -r, arboles del sistema virtual."""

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
                if not ctx.options:
                    outcome.error(f"{prefix}: Es un directorio; usa rmdir si está vacío o rm -r para su contenido")
                    continue
                if ctx.vfs.is_same_or_ancestor(node, ctx.cwd):
                    outcome.error(f"{prefix}: Operación no permitida: contiene el directorio actual; sal primero con cd")
                    continue
                subtree = list(ctx.vfs.iter_subtree(node))
                if any(ctx.vfs.is_protected(child) for child in subtree):
                    outcome.error(f"{prefix}: Operación no permitida: contiene un directorio protegido")
                    continue
                for child in reversed(subtree):
                    ctx.vfs.remove(child)
            else:
                ctx.vfs.remove(node)
            outcome.changed = True
        except VfsError as exc:
            outcome.error(f"{prefix}: {exc.message}")
    return outcome.result()


SPEC = CommandSpec(
    name="rm",
    summary="Elimina archivos; con -r elimina carpetas y su contenido",
    usage="rm [-r|-R] RUTA...",
    examples=("rm notas.txt", "rm a.txt b.txt", "rm -r proyectos"),
    notes=(
        "No hay papelera: lo que borras desaparece del laboratorio.",
        "Usa -r o -R para borrar una carpeta y todo su contenido. No se admite -f.",
        "No se puede borrar el directorio actual ni sus antecesores: sal primero con cd.",
        "/, /home y /home/estudiante están protegidos.",
    ),
    related_intent=intents.ELIMINAR_ARCHIVO,
    handler=run,
)
