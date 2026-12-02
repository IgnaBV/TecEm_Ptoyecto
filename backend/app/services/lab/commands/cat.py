"""cat ARCHIVO...: concatena el contenido de archivos."""

from app.services.lab.commands import intents
from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    usage_error,
)
from app.services.lab.vfs import VfsError


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return usage_error("cat", "falta un operando de archivo")
    chunks: list[str] = []
    errors: list[str] = []
    for operand in operands:
        try:
            node = ctx.vfs.resolve(operand, ctx.cwd)
        except VfsError as exc:
            errors.append(f"cat: {operand}: {exc.message}")
            continue
        if node.is_dir:
            errors.append(f"cat: {operand}: Es un directorio")
            continue
        chunks.append(ctx.vfs.read(node))
    # El frontend añade el salto final: se quita uno si el contenido lo trae.
    stdout = "".join(chunks).removesuffix("\n")
    failed = bool(errors)
    return CommandResult(
        stdout=stdout,
        stderr="\n".join(errors),
        exit_code=1 if failed else 0,
        status="invalid_operation" if failed else "success",
    )


SPEC = CommandSpec(
    name="cat",
    summary="Muestra el contenido de archivos",
    usage="cat ARCHIVO...",
    examples=("cat readme.txt", "cat documentos/bienvenida.txt", "cat a.txt b.txt"),
    notes=(
        "Con varios archivos los muestra uno tras otro (los concatena).",
        "No funciona sobre directorios: usa ls para ver su contenido.",
    ),
    related_intent=intents.LEER_ARCHIVO,
    handler=run,
)
