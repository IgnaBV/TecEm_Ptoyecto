"""help [COMANDO]: lista los comandos o muestra la ayuda detallada de uno."""

from collections.abc import Mapping

from app.services.lab.commands.base import (
    CommandContext,
    CommandResult,
    CommandSpec,
    usage_error,
)


def format_overview(registry: Mapping[str, CommandSpec]) -> str:
    specs = list(registry.values())
    width = max(len(spec.name) for spec in specs) + 3
    lines = ["Comandos disponibles en el simulador de RootQuest:"]
    lines += [f"  {spec.name.ljust(width)}{spec.summary}" for spec in specs]
    lines.append("Escribe «help COMANDO» para ver la ayuda detallada de un comando.")
    return "\n".join(lines)


def format_detail(spec: CommandSpec) -> str:
    lines = [f"{spec.name}: {spec.summary}", f"Uso: {spec.usage}", "Ejemplos:"]
    lines += [f"  {example}" for example in spec.examples]
    if spec.notes:
        lines.append("Notas:")
        lines += [f"  - {note}" for note in spec.notes]
    return "\n".join(lines)


def run(ctx: CommandContext, operands: list[str]) -> CommandResult:
    if len(operands) > 1:
        return usage_error("help", "demasiados argumentos")
    if not operands:
        return CommandResult(stdout=format_overview(ctx.registry))
    spec = ctx.registry.get(operands[0])
    if spec is None:
        return CommandResult(
            stderr=f"help: no hay ayuda para «{operands[0]}»",
            exit_code=1,
            status="invalid_operation",
        )
    return CommandResult(stdout=format_detail(spec))


SPEC = CommandSpec(
    name="help",
    summary="Muestra la ayuda de los comandos",
    usage="help [COMANDO]",
    examples=("help", "help cp"),
    notes=("Sin argumentos lista todos los comandos disponibles.",),
    related_intent=None,
    handler=run,
)
