"""cp ORIGEN DESTINO: copia un archivo (sobrescribe si el destino es un archivo)."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    join_display,
    usage_error,
)
from app.services.lab.vfs import VfsError


def _fail(message: str) -> CommandResult:
    return CommandResult(stderr=f"cp: {message}", exit_code=1, status="invalid_operation")


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return usage_error("cp", "falta un operando de archivo")
    if len(operands) == 1:
        return usage_error("cp", f"falta el archivo de destino después de '{operands[0]}'")
    if len(operands) > 2:
        return usage_error("cp", "demasiados argumentos (se esperan ORIGEN y DESTINO)")
    source_arg, dest_arg = operands
    vfs = ctx.vfs
    try:
        source = vfs.resolve(source_arg, ctx.cwd)
    except VfsError as exc:
        return _fail(f"no se puede acceder a '{source_arg}': {exc.message}")
    if source.is_dir:
        return _fail(f"-r no especificado; se omite el directorio '{source_arg}'")
    try:
        dest = vfs.lookup(dest_arg, ctx.cwd)
        if dest is not None and dest.is_dir:
            parent, name, shown = dest, source.name, join_display(dest_arg, source.name)
        elif dest is not None:
            parent, name, shown = vfs.parent_of(dest), dest.name, dest_arg
        else:
            if dest_arg.endswith("/"):
                return _fail(f"no se puede crear el archivo regular '{dest_arg}': No es un directorio")
            parent, name = vfs.resolve_parent(dest_arg, ctx.cwd)
            shown = dest_arg
    except VfsError as exc:
        return _fail(f"no se puede crear el archivo regular '{dest_arg}': {exc.message}")
    assert parent is not None
    target = vfs.child(parent, name)
    if target is not None and target.id == source.id:
        return _fail(f"'{source_arg}' y '{shown}' son el mismo archivo")
    if target is not None and target.is_dir:
        return _fail(f"no se puede sobrescribir el directorio '{shown}' con un no directorio")
    try:
        vfs.copy_file(source, parent, name)
    except VfsError as exc:
        return _fail(f"no se puede crear el archivo regular '{shown}': {exc.message}")
    return CommandResult(filesystem_changed=True)


SPEC = CommandSpec(
    name="cp",
    summary="Copia archivos",
    usage="cp ORIGEN DESTINO",
    examples=("cp notas.txt copia.txt", "cp notas.txt documentos", "cp readme.txt descargas/leeme.txt"),
    notes=(
        "Si DESTINO es un directorio existente, copia dentro con el mismo nombre.",
        "Si DESTINO es un archivo existente, lo sobrescribe sin avisar.",
        "Solo copia archivos; la opción -r para directorios todavía no está disponible.",
    ),
    related_intent=intents.COPIAR_ARCHIVO,
    handler=run,
)
