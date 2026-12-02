"""ls [RUTA...]: lista nombres ordenados; los directorios terminan en '/'."""

from app.models.lab import LabNode
from app.services.lab.commands import intents
from app.services.lab.commands.base import CommandContext, CommandResult, CommandSpec, Outcome
from app.services.lab.vfs import VfsError


def _entry(node: LabNode) -> str:
    return node.name + "/" if node.is_dir else node.name


def _listing(ctx: CommandContext, directory: LabNode) -> str:
    return "\n".join(_entry(child) for child in ctx.vfs.children(directory))


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if not operands:
        return CommandResult(stdout=_listing(ctx, ctx.cwd))
    outcome = Outcome()
    files: list[str] = []
    directories: list[tuple[str, LabNode]] = []
    for operand in operands:
        try:
            node = ctx.vfs.resolve(operand, ctx.cwd)
        except VfsError as exc:
            outcome.error(f"ls: no se puede acceder a '{operand}': {exc.message}")
            continue
        if node.is_dir:
            directories.append((operand, node))
        else:
            files.append(operand)
    # Como GNU: primero los archivos y despues cada directorio (con encabezado
    # "ruta:" si se pidieron varias rutas), separados por una linea en blanco.
    blocks: list[str] = []
    if files:
        blocks.append("\n".join(sorted(files)))
    with_headers = len(operands) > 1
    for operand, node in sorted(directories, key=lambda item: item[0]):
        listing = _listing(ctx, node)
        if with_headers:
            blocks.append(f"{operand}:" + (f"\n{listing}" if listing else ""))
        else:
            blocks.append(listing)
    outcome.out = blocks
    return outcome.result(separator="\n\n")


SPEC = CommandSpec(
    name="ls",
    summary="Lista el contenido de un directorio",
    usage="ls [RUTA...]",
    examples=("ls", "ls documentos", "ls /home/estudiante"),
    notes=(
        "Sin argumentos lista el directorio actual.",
        "Los directorios se muestran terminados en '/'.",
        "Las opciones como -l o -a todavía no están disponibles en el simulador.",
    ),
    related_intent=intents.LISTAR_ARCHIVOS,
    handler=run,
)
