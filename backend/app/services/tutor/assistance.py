"""Clasificacion determinista del tipo de asistencia en misiones (docs/CONTRACT_PHASE6_1.md §1).

Solo decide la categoria y el motivo de una pregunta. No responde, no registra nada y no
llama al modelo: el llamador le pasa la intencion y las rutas resueltas solo si el modelo
ya la acepto. Las respuestas penalizables se entregan despues, con ``PendingClaim``.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.services.missions.catalog import HOME
from app.services.missions.conditions import (
    CommandSucceeded,
    Condition,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)
from app.services.tutor.mission_context import MissionTutorContext, ObjectiveView, condition_path
from app.services.tutor.parameters import normalize

AssistanceKind = Literal["conceptual", "contextual", "solution_request"]
Reason = Literal[
    "negation", "definition", "error_meaning", "solution", "contextual", "operand", "uncertain", "plain"
]


@dataclass(frozen=True)
class Verdict:
    """Categoria de la pregunta y el motivo que la decidio."""

    kind: AssistanceKind
    reason: Reason
    # Solo en definiciones: "mision" u "objetivo".
    term: str | None = None


@dataclass(frozen=True)
class PendingClaim:
    """Ayuda penalizable que el endpoint debe registrar antes de entregarla (§6)."""

    attempt_id: str
    kind: Literal["tutor_contextual", "tutor_solution"]
    objective_key: str | None = None
    assist_level: int | None = None


def _clean(text: str) -> str:
    return normalize(text).strip().lstrip("¿¡ ").strip()


# §1.1 Negacion de ayuda: una negacion + verbo de entrega (o peticion negada) + sustantivo de ayuda.
_GIVE_VERBS = r"des|dar|darme|digas|decir|pases|pasar|muestres|mostrar|resuelvas|resolver|resuelva|escribas|escribir"
_NEGATED_GIVE = re.compile(rf"\b(?:no|sin|nunca|jamas)\b[^.?!;]{{0,40}}?\b(?:{_GIVE_VERBS})\b")
_HELP_NOUN = re.compile(r"\b(?:solucion\w*|respuesta\w*|pistas?|comandos|ordenes|pasos|resuelv\w*)\b")
_NEGATED_REQUEST = re.compile(
    r"\bno (?:quiero|necesito|busco|pido)\b[^.?!;]{0,20}?"
    r"\b(?:solucion\w*|respuesta\w*|comandos|ordenes|pasos|pistas?)\b"
)

# §1.2 Preguntas de definicion y de significado de un error.
_DEFINITION = re.compile(r"^(?:que es|que son)\s+(?:una?\s+|el\s+|la\s+|los\s+|las\s+)?(mision|objetivo)s?\b")
_ERROR_MEANING = re.compile(
    r"\bque (?:significa|quiere decir) (?:este |ese |el |un )?error\b"
    r"|\bpor que (?:falla|me (?:da|sale) error|da error|sale error|no funciona|no me funciona)\b"
)

# §1.3 Peticion explicita de resolver la mision entera.
_SOLUTION_ASK = re.compile(r"\b(?:cual es|dame|dime) la (?:solucion|respuesta)\b")
_REQUEST_VERB = re.compile(r"\b(?:dame|dime|escribe|escribeme|pasame|muestrame|resuelve\w*|haz|hazme)\b")
_SOLUTION_OBJECT = re.compile(
    r"\b(?:todos los|todas las|los|todos|todas)\s+(?:comandos|ordenes|pasos)\b"
    r"|\b(?:la|esta) mision\b|\bla (?:solucion|respuesta)\b"
)

# §1.4 Referencias a avanzar en la mision (no basta la palabra "mision" u "objetivo").
_COMMAND_NEED = re.compile(r"\b(?:que|cual|cuales) (?:comando|orden|paso)s? (?:necesito|tengo que|debo|hay que|uso|me sirve)\b")
_PROGRESS_WORD = re.compile(
    r"\b(?:objetivo|mision|cumplir|completar|terminar|pasar|siguiente|primer[oa]?|segund[oa]|tercer[oa]|cuart[oa]|quint[oa])\b"
)
_CONTEXT_PATTERNS = (
    re.compile(r"\bque me falta (?:para|en)\b"),
    re.compile(r"\bsiguiente paso\b"),
    # "¿Qué hago con este error?" es conceptual: se excluye esa forma.
    re.compile(r"\bque (?:hago|tengo que hacer|debo hacer)\b(?!\s+con\s+(?:este|ese|el)\s+error\b)"),
    re.compile(r"\bcomo (?:cumplo|completo|termino|paso|supero|hago|resuelvo) (?:el|este|la|esta|mi) (?:objetivo|mision|paso)\b"),
    re.compile(r"\bayuda(?:me)? con (?:el|este|la|esta) (?:objetivo|mision)\b"),
    re.compile(r"\bestoy atascad"),
    re.compile(r"\bno se (?:como seguir|que hacer|como avanzar)\b"),
    re.compile(r"\b(?:carpeta|archivo|directorio|ruta)\b.*\b(?:exacta|que pide|del objetivo|de la mision)\b"),
)

# §1.6 Menciones de la mision que, si el modelo se abstiene, piden aclaracion sin penalizar.
_MISSION_WORDS = re.compile(r"\b(?:mision|objetivo|solucion|respuesta|pistas?)\b")

# Ordinales de objetivo: (indice en el catalogo, patron).
_ORDINALS: tuple[tuple[int, re.Pattern[str]], ...] = (
    (0, re.compile(r"\bprimer(?:o|a)?\b|\b1\b")),
    (1, re.compile(r"\bsegund[oa]\b|\b2\b")),
    (2, re.compile(r"\btercer(?:o|a)?\b|\b3\b")),
    (3, re.compile(r"\bcuart[oa]\b|\b4\b")),
    (4, re.compile(r"\bquint[oa]\b|\b5\b")),
)


def _is_negated_help(norm: str) -> bool:
    if _NEGATED_REQUEST.search(norm):
        return True
    return bool(_NEGATED_GIVE.search(norm) and _HELP_NOUN.search(norm))


def _is_solution_request(norm: str) -> bool:
    if _SOLUTION_ASK.search(norm):
        return True
    return bool(_REQUEST_VERB.search(norm) and _SOLUTION_OBJECT.search(norm))


def _is_contextual(norm: str) -> bool:
    if _COMMAND_NEED.search(norm) and _PROGRESS_WORD.search(norm):
        return True
    return any(pattern.search(norm) for pattern in _CONTEXT_PATTERNS)


# ---------------------------------------------------------------------------
# Rutas y operandos (§1.5)
# ---------------------------------------------------------------------------
def resolve_path(value: str, cwd: str) -> str:
    """Ruta absoluta normalizada de ``value`` desde ``cwd``. ``~`` es HOME; ``..`` y ``.`` se resuelven."""
    if value == "~" or value.startswith("~/"):
        value = HOME + value[1:]
    elif not value.startswith("/"):
        value = posixpath.join(cwd, value)
    return posixpath.normpath(value)


def advances(intent: str, condition: Condition) -> bool:
    """True si la intencion del modelo haria avanzar esa condicion (tabla de §1.5)."""
    match intent:
        case "crear_directorio":
            return isinstance(condition, PathExists) and condition.node_type == "directory"
        case "crear_archivo":
            return isinstance(condition, PathExists) and condition.node_type in (None, "file")
        case "eliminar_archivo":
            return isinstance(condition, PathAbsent)
        case "mover_archivo":
            return isinstance(condition, (PathAbsent, PathExists, FileContentEquals))
        case "copiar_archivo":
            return isinstance(condition, (PathExists, FileContentEquals))
        case "cambiar_directorio":
            return isinstance(condition, (CwdIs, Visited)) or (
                isinstance(condition, CommandSucceeded) and condition.command == "cd"
            )
        case "listar_archivos":
            return isinstance(condition, CommandSucceeded) and condition.command == "ls"
        case "leer_archivo":
            return isinstance(condition, CommandSucceeded) and condition.command == "cat"
    return False


def matching_objective(
    intent: str | None, operand_paths: Sequence[str], mission: MissionTutorContext
) -> ObjectiveView | None:
    """Objetivo pendiente cuya condicion coincide EXACTAMENTE con una ruta resuelta y que la intencion avanza.

    Que coincida solo el nombre final (basename) en otra ruta no cuenta.
    """
    if intent is None or not operand_paths:
        return None
    wanted = set(operand_paths)
    for objective in mission.pending:
        for condition in objective.conditions:
            path = condition_path(condition)
            if path is not None and path in wanted and advances(intent, condition):
                return objective
    return None


def classify_assistance(
    text: str,
    mission: MissionTutorContext,
    *,
    intent: str | None = None,
    operand_paths: Sequence[str] = (),
    model_abstained: bool = False,
) -> Verdict:
    """Tipo de asistencia de ``text`` (§1), en el orden del contrato.

    Sin ``intent`` solo se aplican los pasos que no dependen del modelo. ``model_abstained``
    indica que el modelo no ha decidido ninguna intencion (paso 6).
    """
    norm = _clean(text)
    if _is_negated_help(norm):
        return Verdict("conceptual", "negation")
    definition = _DEFINITION.search(norm)
    if definition is not None:
        return Verdict("conceptual", "definition", term=definition.group(1))
    if _ERROR_MEANING.search(norm):
        return Verdict("conceptual", "error_meaning")
    if _is_solution_request(norm):
        return Verdict("solution_request", "solution")
    if _is_contextual(norm):
        return Verdict("contextual", "contextual")
    if matching_objective(intent, operand_paths, mission) is not None:
        return Verdict("contextual", "operand")
    if model_abstained and _MISSION_WORDS.search(norm):
        return Verdict("conceptual", "uncertain")
    return Verdict("conceptual", "plain")


def _ordinal_objective(norm: str, mission: MissionTutorContext) -> ObjectiveView | None:
    for index, pattern in _ORDINALS:
        if pattern.search(norm):
            if index < len(mission.objectives) and not mission.objectives[index].completed:
                return mission.objectives[index]
            return None
    return None


def _named_objective(text: str, mission: MissionTutorContext) -> ObjectiveView | None:
    """Objetivo pendiente cuyo nombre final aparece citado en el texto."""
    lowered = text.lower()
    for name, key in mission.pending_targets.items():
        if re.search(rf"(?<![\w.-]){re.escape(name.lower())}(?![\w.-])", lowered):
            return next((objective for objective in mission.pending if objective.key == key), None)
    return None


def choose_objective(
    text: str,
    mission: MissionTutorContext,
    *,
    intent: str | None = None,
    operand_paths: Sequence[str] = (),
) -> ObjectiveView | None:
    """Objetivo pendiente al que se refiere la pregunta contextual (§2, "Eleccion del objetivo").

    1. Ordinal ("primer", "segundo"...) si ese objetivo sigue pendiente.
    2. Objetivo pendiente que la orden del modelo haria avanzar (operand_paths).
    3. Objetivo pendiente cuyo nombre aparece en el texto.
    4. Primer objetivo pendiente del catalogo.
    """
    pending = mission.pending
    if not pending:
        return None
    by_ordinal = _ordinal_objective(_clean(text), mission)
    if by_ordinal is not None:
        return by_ordinal
    by_operand = matching_objective(intent, operand_paths, mission)
    if by_operand is not None:
        return by_operand
    by_name = _named_objective(text, mission)
    return by_name if by_name is not None else pending[0]
