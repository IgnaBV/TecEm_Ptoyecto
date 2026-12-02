"""mv ORIGEN DESTINO: mueve o renombra archivos y directorios."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    join_display,
    usage_error,
)
from app.services.lab.vfs import VfsError, VfsErrorKind

_PROTECTED = "Operación no permitida: es un directorio protegido del laboratorio"


def _fail(message: str) -> CommandResult:
    return CommandResult(stderr=f"mv: {message}", exit_code=1, status="invalid_operation")


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return usage_error("mv", "falta un operando de archivo")
    if len(operands) == 1:
        return usage_error("mv", f"falta el archivo de destino después de '{operands[0]}'")
    if len(operands) > 2:
        return usage_error("mv", "demasiados argumentos (se esperan ORIGEN y DESTINO)")
    source_arg, dest_arg = operands
    vfs = ctx.vfs
    try:
        source = vfs.resolve(source_arg, ctx.cwd)
    except VfsError as exc:
        return _fail(f"no se puede mover '{source_arg}': {exc.message}")
    if vfs.is_protected(source):
        return _fail(f"no se puede mover '{source_arg}': {_PROTECTED}")
    try:
        dest = vfs.lookup(dest_arg, ctx.cwd)
        if dest is not None and dest.is_dir:
            parent, name, shown = dest, source.name, join_display(dest_arg, source.name)
        elif dest is not None:
            parent, name, shown = vfs.parent_of(dest), dest.name, dest_arg
        else:
            parent, name = vfs.resolve_parent(dest_arg, ctx.cwd)
            shown = dest_arg
    except VfsError as exc:
        return _fail(f"no se puede mover '{source_arg}' a '{dest_arg}': {exc.message}")
    assert parent is not None
    if source.is_dir and vfs.is_same_or_ancestor(source, parent):
        return _fail(f"no se puede mover '{source_arg}' a un subdirectorio de sí mismo")
    target = vfs.child(parent, name)
    if target is not None and target.id == source.id:
        return _fail(f"'{source_arg}' y '{shown}' son el mismo archivo")
    if target is not None:
        if target.is_dir and not source.is_dir:
            return _fail(f"no se puede sobrescribir el directorio '{shown}' con un no directorio")
        if source.is_dir and not target.is_dir:
            return _fail(
                f"no se puede sobrescribir el no directorio '{shown}' con el directorio '{source_arg}'"
            )
        if target.is_dir:
            return _fail(f"no se puede mover '{source_arg}' a '{shown}': El archivo ya existe")
    try:
        # Se valida todo antes de tocar nada: asi no quedan estados a medias.
        vfs.check_move(source, parent, name)
    except VfsError as exc:
        if exc.kind is VfsErrorKind.INTO_ITSELF:
            return _fail(f"no se puede mover '{source_arg}' a un subdirectorio de sí mismo")
        return _fail(f"no se puede mover '{source_arg}' a '{shown}': {exc.message}")
    if target is not None:  # archivo -> archivo: se sobrescribe (como GNU)
        vfs.remove(target)
    vfs.move(source, parent, name)
    return CommandResult(filesystem_changed=True)


SPEC = CommandSpec(
    name="mv",
    summary="Mueve o renombra archivos y directorios",
    usage="mv ORIGEN DESTINO",
    examples=("mv copia.txt tareas.txt", "mv notas.txt documentos", "mv proyectos trabajos"),
    notes=(
        "Si DESTINO es un directorio existente, mueve ORIGEN dentro de él.",
        "Si DESTINO es un archivo existente, lo sobrescribe sin avisar.",
        "No se puede mover un directorio dentro de sí mismo.",
        "/, /home y /home/estudiante están protegidos.",
    ),
    related_intent=intents.MOVER_ARCHIVO,
    handler=run,
)
