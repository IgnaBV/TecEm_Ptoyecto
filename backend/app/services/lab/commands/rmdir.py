"""Elimina directorios vacios del sistema virtual."""

from app.services.lab.commands.base import CommandContext, CommandResult, CommandSpec, Outcome, usage_error
from app.services.lab.vfs import VfsError


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return usage_error("rmdir", "falta un operando")
    outcome = Outcome()
    for operand in operands:
        try:
            node = ctx.vfs.resolve(operand, ctx.cwd)
            if ctx.vfs.is_protected(node) or ctx.vfs.is_same_or_ancestor(node, ctx.cwd):
                outcome.error(f"rmdir: '{operand}': Operación no permitida: directorio protegido o actual")
            elif not node.is_dir:
                outcome.error(f"rmdir: '{operand}': No es un directorio")
            elif ctx.vfs.children(node):
                outcome.error(f"rmdir: '{operand}': El directorio no está vacío; revisa su contenido con ls")
            else:
                ctx.vfs.remove(node)
                outcome.changed = True
        except VfsError as exc:
            outcome.error(f"rmdir: '{operand}': {exc.message}")
    return outcome.result()


SPEC = CommandSpec(
    name="rmdir", summary="Elimina carpetas vacías", usage="rmdir DIRECTORIO...",
    examples=("rmdir proyectos",),
    notes=("Si tiene contenido, revísalo con ls antes de usar rm -r.",
           "No se pueden borrar /, /home, /home/estudiante ni el directorio actual o sus antecesores."),
    related_intent=None, handler=run,
)
