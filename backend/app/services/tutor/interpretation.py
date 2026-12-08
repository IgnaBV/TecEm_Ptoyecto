"""Interpretacion de la frase del estudiante (docs/CONTRACT_PHASE5.md §6.4, §6.5 y §8.1).

- ``classify`` llama a ``predict_educational`` (no duplica la inferencia). Nunca
  expone probabilidades: solo guarda intencion, abstencion y mensaje.
- ``detect_unsupported`` (§6.5) es determinista y se evalua ANTES del modelo.
- ``coherence_conflict`` (§6.4) es una regla conservadora: no clasifica, solo
  impide recomendar un comando cuando el texto nombra una accion destructiva o
  de movimiento que el modelo no ha aceptado como tal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.schemas.ai import EducationalPredictRequest
from app.services.ai.errors import AIServiceError, PredictionInputError
from app.services.ai.inference_service import predict_educational
from app.services.ai.registry import AIModelRegistry
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.tutor.parameters import normalize

# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ModelOutcome:
    """Resultado del clasificador ya saneado (sin probabilidades)."""

    available: bool
    accepted: bool = False
    intent: str | None = None
    abstention_reason: str | None = None
    message: str = ""


def classify(text: str, registry: AIModelRegistry) -> ModelOutcome:
    """Intencion decidida por el modelo educativo, o abstencion. Nunca lanza."""
    if not registry.educational.available:
        return ModelOutcome(available=False)
    try:
        result = predict_educational(registry, EducationalPredictRequest(text=text))
    except PredictionInputError:
        return ModelOutcome(available=True, abstention_reason="invalid_input",
                            message="No he podido interpretar esa frase. Escríbela de otra forma.")
    except AIServiceError:
        return ModelOutcome(available=False)
    return ModelOutcome(
        available=True,
        accepted=bool(result.accepted),
        intent=result.intent,
        abstention_reason=result.abstention_reason,
        message=result.message,
    )


# ---------------------------------------------------------------------------
# §6.5 Comandos y opciones no soportados (reglas deterministas)
# ---------------------------------------------------------------------------
# Comandos Linux conocidos que el simulador NO tiene, con una pista breve.
UNSUPPORTED_COMMANDS: dict[str, str] = {
    "grep": "Para buscar entre los nombres de una carpeta usa `ls`.",
    "find": "Para ver qué hay en una carpeta usa `ls`.",
    "chmod": "En el laboratorio no existen los permisos de archivos.",
    "chown": "En el laboratorio no existen los propietarios de archivos.",
    "sudo": "En el laboratorio no hay permisos de administrador.",
    "apt": "En el laboratorio no se instalan programas.",
    "nano": "Para ver un archivo usa `cat`.",
    "vim": "Para ver un archivo usa `cat`.",
    "echo": "Para ver el contenido de un archivo usa `cat`.",
    "less": "Para ver un archivo usa `cat`.",
    "head": "Para ver un archivo usa `cat`.",
    "tail": "Para ver un archivo usa `cat`.",
    "ln": "En el laboratorio no hay enlaces.",
    "tar": "En el laboratorio no se comprimen archivos.",
    "zip": "En el laboratorio no se comprimen archivos.",
    "kill": "En el laboratorio no hay procesos que detener.",
    "ps": "En el laboratorio no hay procesos que mostrar.",
    "man": "Para ayuda sobre el laboratorio escribe `help`.",
}

# Comandos del laboratorio que pueden llevar una opcion no soportada.
_LAB_COMMAND_WORDS = re.compile(
    r"\b(" + "|".join(sorted(COMMAND_REGISTRY, key=len, reverse=True)) + r")\b"
)
_OPTION_RE = re.compile(r"(?:^|\s)(--?[A-Za-z][A-Za-z0-9]{0,3})(?=\s|$|[.,;:!?])")
_RECURSIVE_LETTERS = frozenset({"r", "R", "rf", "fr", "Rf"})
_UNSUPPORTED_WORD_RE = re.compile(
    r"\b(" + "|".join(sorted(UNSUPPORTED_COMMANDS, key=len, reverse=True)) + r")\b"
)


def _mv_directory_hint() -> str:
    """`mv` no tiene opciones, pero ya mueve directorios: se toma el ejemplo del registro."""
    example = COMMAND_REGISTRY["mv"].examples[-1]
    return (
        "En el laboratorio `mv` no tiene opciones, pero ya mueve directorios con todo su contenido "
        f"sin ninguna opción: `{example}`."
    )


def recursive_option_hint(command: str | None, option: str) -> str | None:
    """Pista para -r/-R (o combinados) en rm, cp o mv; None en cualquier otro caso.

    ``option`` puede venir con o sin guiones. Se usa en diagnósticos e interpretación
    para que ambos den el mismo mensaje.
    """
    if command not in ("rm", "cp", "mv") or option.lstrip("-") not in _RECURSIVE_LETTERS:
        return None
    if command == "mv":
        return _mv_directory_hint()
    if command == "rm":
        return "Usa rm -r para carpetas; -f y las opciones combinadas no están disponibles."
    return "En el laboratorio no se pueden copiar directorios con su contenido."


@dataclass(frozen=True)
class UnsupportedFinding:
    """Comando, opcion o borrado recursivo que el laboratorio no soporta."""

    kind: Literal["command", "option"]
    name: str
    command: str | None = None
    hint: str | None = None


def detect_unsupported(text: str) -> UnsupportedFinding | None:
    """Primer caso no soportado en ``text`` (o None). No llama al modelo."""
    norm = normalize(text)
    command_match = _LAB_COMMAND_WORDS.search(norm)
    if command_match is not None:
        for option_match in _OPTION_RE.finditer(text):
            option = option_match.group(1)
            command = command_match.group(1)
            if command == "rm" and option in ("-r", "-R"):
                continue
            hint = recursive_option_hint(command, option)
            return UnsupportedFinding(kind="option", name=option, command=command, hint=hint)
    word = _UNSUPPORTED_WORD_RE.search(norm)
    if word is not None:
        name = word.group(1)
        return UnsupportedFinding(kind="command", name=name, hint=UNSUPPORTED_COMMANDS[name])
    return None


# ---------------------------------------------------------------------------
# §6.4 Coherencia entre texto y clasificacion
# ---------------------------------------------------------------------------
# Raiz del verbo -> intencion que le corresponde.
_VERB_INTENTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("eliminar_archivo", re.compile(r"\b(borr|elimin|suprim|quit)\w*")),
    ("mover_archivo", re.compile(r"\b(mov|muev|renombr|cambia\s+(?:el\s+)?nombre)\w*")),
    ("copiar_archivo", re.compile(r"\b(copi|duplic)\w*")),
)


def coherence_conflict(text: str, intent: str) -> bool:
    """True si el texto nombra una accion destructiva/movimiento/copia distinta de ``intent``."""
    norm = normalize(text)
    return any(
        pattern.search(norm) is not None and intent != verb_intent
        for verb_intent, pattern in _VERB_INTENTS
    )


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------
_NEGATION_RE = re.compile(r"\b(no|nunca|jamas|tampoco)\b")
_QUESTION_START_RE = re.compile(r"^(como|que hace|para que|cual es|que es)\b")


def has_negation(text: str) -> bool:
    return _NEGATION_RE.search(normalize(text)) is not None


# §3.6 bis: "para que sirve X", "que hace X", "que es X", "como se usa X" con X un comando.
_COMMAND_QUESTION_RE = re.compile(
    r"^(?:para que (?:sirve|se usa|se utiliza)|que (?:hace|es)|como (?:se usa|se utiliza|uso|utilizo|funciona)|explicame|ayuda (?:con|sobre))"
    r"\s+(?:el comando\s+|la orden\s+)?`?([a-z]+)`?\s*[?.!]*$"
)

# Solo preguntas generales completas: los nombres concretos siguen pasando por
# la validacion contextual y por la politica de asistencia de las misiones.
_GENERAL_QUESTIONS: tuple[tuple[str, str], ...] = (
    ("mkdir", r"crear (?:una carpeta|un directorio)"),
    ("touch", r"crear un archivo"),
    ("rm", r"(?:borrar|eliminar|quitar|suprimir) un archivo"),
    ("cp", r"(?:copiar|duplicar) un archivo"),
    ("mv", r"(?:mover|renombrar|cambiar el nombre de) (?:un archivo|una carpeta|un directorio)"),
    ("cat", r"(?:leer un archivo|ver el contenido de un archivo)"),
    ("ls", r"(?:listar archivos|ver (?:los archivos|el contenido) de una carpeta)"),
    ("cd", r"(?:cambiar de carpeta|entrar (?:a|en) una carpeta|subir un nivel|volver a la carpeta anterior)"),
    ("pwd", r"(?:saber donde estoy|ver (?:mi ubicacion|la ruta actual))"),
    ("clear", r"(?:limpiar|borrar) (?:la terminal|la pantalla)"),
)


def detect_command_question(text: str) -> str | None:
    """Nombre del comando si ``text`` es una pregunta conceptual sobre el (§3.6 bis).

    Solo cuentan los comandos de ``COMMAND_REGISTRY``: "¿para qué sirve volar?" devuelve None.
    """
    norm = " ".join(normalize(text).strip().lstrip(" ¿¡").split())
    norm = re.sub(r"^(?:hola[, ]+|por favor[, ]+)", "", norm)
    norm = re.sub(r"[, ]+por favor[?.!]*$", "", norm)
    if not has_negation(text) and re.search(
        r"\b(?:borrar|borro|borra|eliminar|elimino|elimina|quitar|quito|quita|suprimir)\s+"
        r"(?:(?:una?|la|el|esta|este|mi)\s+)?(?:carpeta|directorio)s?\b", norm
    ):
        return "rmdir"
    if re.fullmatch(r"rm\s+-[rR](?:\s+.+)?", text.strip()):
        return "rmdir"
    norm = re.sub(r"^(?:me puedes explicar|puedes explicarme|explicame) como ", "como ", norm)
    norm = re.sub(r"^como (?:hago para |puedo |se puede )", "como ", norm)
    norm = re.sub(r"^como (creo|borro|elimino|copio|duplico|muevo|renombro|leo|limpio)\b",
                  lambda m: "como " + {"creo": "crear", "borro": "borrar", "elimino": "eliminar",
                  "copio": "copiar", "duplico": "duplicar", "muevo": "mover", "renombro": "renombrar",
                  "leo": "leer", "limpio": "limpiar"}[m[1]], norm)
    for command, action in _GENERAL_QUESTIONS:
        if re.fullmatch(
            rf"(?:como (?:puedo |se puede )?|(?:que comando (?:uso|sirve) para )){action}[?.!]*", norm
        ):
            return command
    match = _COMMAND_QUESTION_RE.match(norm)
    if match is None or match.group(1) not in COMMAND_REGISTRY:
        return None
    return match.group(1)


def is_how_question(text: str) -> bool:
    """Pregunta de tipo "cómo..." o con signo de interrogacion (§8.1)."""
    if "?" in text:
        return True
    return _QUESTION_START_RE.match(normalize(text).lstrip(" ¿¡")) is not None
