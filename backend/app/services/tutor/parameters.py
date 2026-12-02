"""Extraccion determinista de operandos (docs/CONTRACT_PHASE5.md §5).

- Trabaja sobre el texto ORIGINAL: respeta mayusculas, extensiones y acentos.
- Es conservadora: ante la duda no extrae y NUNCA inventa un nombre. Si falta
  algo, lo indica en ``missing`` para que el tutor pida aclaracion.
- No decide la intencion (eso lo hace el modelo): solo extrae los operandos de
  la intencion que el modelo ya acepto.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.services.lab.parser import tokenize

# ---------------------------------------------------------------------------
# Vocabulario
# ---------------------------------------------------------------------------
STOP_WORDS = frozenset({"en", "dentro", "y", "para", "a", "al", "como", "con", "que", "de", "del"})

# Palabras que pueden seguir a "carpeta/archivo..." sin ser un nombre.
FUNCTIONAL_WORDS = frozenset(
    {
        "llamada", "llamado", "llamadas", "llamados", "denominada", "denominado",
        "actual", "anterior", "nueva", "nuevo", "nuevas", "nuevos", "personal", "padre",
        "superior", "principal", "raiz", "raíz", "vacia", "vacía", "vacio", "vacío",
        "el", "la", "los", "las", "un", "una", "unos", "unas", "lo",
        "mi", "mis", "tu", "tus", "su", "sus", "este", "esta", "ese", "esa", "aquel", "aquella",
        "esto", "eso", "donde", "dónde", "cual", "cuál", "que", "qué", "por", "favor",
        "nombre", "otro", "otra", "otros", "otras", "mismo", "misma", "entera", "entero",
        "completa", "completo", "también", "tambien", "ahora", "aqui", "aquí", "ahi", "ahí",
        "se", "le", "me", "te", "nos", "no", "si", "sí", "ya", "luego", "despues", "después",
        "o", "u", "e", "ni", "pero", "hasta", "desde", "hacia", "sobre", "entre",
        "contenido", "todo", "toda", "todos", "todas", "ella", "ellas", "ellos", "él",
        "archivos", "archivo", "carpetas", "carpeta", "directorios", "directorio",
        "ficheros", "fichero", "lo", "hay", "esta", "estos", "estas",
    }
) | STOP_WORDS

_LEADING_PUNCT = "¿¡(\"'«“‘["
_TRAILING_PUNCT = "?!,;:)\"'»”’]."
_SENTENCE_PUNCT = set("?!,;:.")

_QUOTED_RE = re.compile(r"\"([^\"]+)\"|'([^']+)'|«([^»]+)»|“([^”]+)”")
_MARKER_RE = re.compile(
    r"\b(?:llamad[oa]s?|denominad[oa]s?|con\s+(?:el\s+)?nombre(?:\s+de)?|que\s+se\s+llame)\b",
    re.IGNORECASE,
)
_KEYWORD_RE = re.compile(r"\b(?:carpeta|directorio|archivo|fichero)\s+(\S+)", re.IGNORECASE)
_FILE_RE = re.compile(r"[\w-][\w.-]*\.[A-Za-z0-9]{1,8}")
_PATH_RE = re.compile(r"[\w.~-]*(?:/[\w.~-]*)+")
_TOKEN_RE = re.compile(r"\S+")
_DEST_RE = re.compile(
    r"^\s*,?\s*(?:como|a|al|en|hacia|dentro\s+de)\s+"
    r"(?:(?:la|el|los|las|un|una|mi|tu)\s+)?"
    r"(?:(?:carpeta|directorio|archivo|fichero)\s+)?"
    r"(?:(?:llamad[oa]|de\s+nombre)\s+)?",
    re.IGNORECASE,
)
_LOCATION_RE = re.compile(
    r"\b(?:en|dentro\s+de)\s+(?:(?:la|el|mi|tu)\s+)?(?P<kw>(?:carpeta|directorio)\s+)?(?P<name>\S+)",
    re.IGNORECASE,
)

# Patrones de cd sin nombre (se aplican al texto normalizado, sin acentos).
_CD_PARENT_RE = re.compile(
    r"\b(?:sub(?:e|ir|o|amos)|volver\s+atras|vuelve\s+atras|vuelvo\s+atras|regresa(?:r)?\s+atras"
    r"|(?:directorio|carpeta)\s+(?:padre|anterior|superior|de\s+arriba)|nivel\s+(?:hacia\s+)?arriba"
    r"|un\s+nivel)\b"
)
_CD_HOME_RE = re.compile(
    r"\b(?:(?:directorio|carpeta)\s+(?:personal|de\s+inicio|home)|inicio|home|casa)\b"
)

_SAFE_ARG_RE = re.compile(r"[\w.,+@%=:/~-]+")

# Etiquetas de operandos faltantes (se muestran al estudiante).
MISSING_LABELS: dict[str, tuple[str, ...]] = {
    "crear_directorio": ("nombre del directorio",),
    "crear_archivo": ("nombre del archivo",),
    "cambiar_directorio": ("directorio de destino",),
    "leer_archivo": ("nombre del archivo",),
    "eliminar_archivo": ("nombre del archivo",),
    "copiar_archivo": ("archivo de origen", "nombre de la copia"),
    "mover_archivo": ("archivo de origen", "destino"),
}

_SINGLE_OPERAND = frozenset(
    {"crear_directorio", "crear_archivo", "cambiar_directorio", "leer_archivo", "eliminar_archivo"}
)
_TWO_OPERANDS = frozenset({"copiar_archivo", "mover_archivo"})
# Intenciones cuyos operandos deben existir: pueden usar nombres reales del VFS.
_EXISTING_OPERAND = frozenset(
    {"cambiar_directorio", "leer_archivo", "eliminar_archivo", "listar_archivos",
     "copiar_archivo", "mover_archivo"}
)


# ---------------------------------------------------------------------------
# Resultado
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Candidate:
    value: str
    start: int
    end: int
    rule: str


@dataclass(frozen=True)
class OperandResult:
    """Operandos extraidos para una intencion."""

    operands: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    # Varios nombres donde se esperaba uno: se pide aclaracion.
    multiple: tuple[str, ...] = ()
    # Nombre de varias palabras sin comillas que no se puede delimitar.
    ambiguous_name: bool = False
    # Directorio donde crear (``crear_*`` con "en la carpeta X").
    location: str | None = None
    notes: tuple[str, ...] = field(default=())

    @property
    def complete(self) -> bool:
        return not self.missing and not self.multiple and not self.ambiguous_name


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def normalize(text: str) -> str:
    """Minusculas y sin acentos (solo para detectar palabras clave, nunca para nombres)."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _clean(token: str) -> tuple[str, bool]:
    """Quita puntuacion pegada. Devuelve ``(limpio, habia_puntuacion_final)``."""
    start = 0
    while start < len(token) and token[start] in _LEADING_PUNCT:
        start += 1
    end = len(token)
    trailing = False
    while end > start and token[end - 1] in _TRAILING_PUNCT:
        if token[end - 1] in _SENTENCE_PUNCT:
            trailing = True
        end -= 1
    return token[start:end], trailing


def _mask_quotes(text: str) -> tuple[str, list[Candidate]]:
    quoted: list[Candidate] = []

    def repl(match: re.Match[str]) -> str:
        value = next(g for g in match.groups() if g is not None).strip()
        if value:
            quoted.append(Candidate(value, match.start(), match.end(), "quoted"))
        return " " * (match.end() - match.start())

    return _QUOTED_RE.sub(repl, text), quoted


def _tokens(text: str, start: int = 0) -> Iterable[tuple[str, bool, int, int]]:
    for match in _TOKEN_RE.finditer(text, start):
        cleaned, trailing = _clean(match.group())
        yield cleaned, trailing, match.start(), match.end()


def _is_name_word(word: str) -> bool:
    return bool(word) and word.lower() not in FUNCTIONAL_WORDS and any(c.isalnum() for c in word)


def _marker_candidates(masked: str) -> tuple[list[Candidate], bool]:
    found: list[Candidate] = []
    ambiguous = False
    for marker in _MARKER_RE.finditer(masked):
        words: list[str] = []
        first = last = -1
        stopped_by_punct = False
        reached_end = True
        for cleaned, trailing, start, end in _tokens(masked, marker.end()):
            if not cleaned or cleaned.lower() in STOP_WORDS:
                reached_end = False
                break
            words.append(cleaned)
            first = start if first < 0 else first
            last = end
            if trailing:
                stopped_by_punct = True
                break
        if not words:
            continue
        if stopped_by_punct:
            reached_end = masked[last:].strip(" \t" + "".join(_SENTENCE_PUNCT)) == ""
        if len(words) == 1:
            if _is_name_word(words[0]):
                found.append(Candidate(words[0], first, last, "marker"))
        elif len(words) <= 3 and reached_end:
            found.append(Candidate(" ".join(words), first, last, "marker"))
        else:
            ambiguous = True
    return found, ambiguous


def _token_candidates(masked: str) -> list[Candidate]:
    found: list[Candidate] = []
    for cleaned, _, start, end in _tokens(masked):
        if not cleaned:
            continue
        if "/" in cleaned:
            if _PATH_RE.fullmatch(cleaned) and cleaned.lower() not in ("y/o",):
                found.append(Candidate(cleaned, start, end, "path"))
        elif _FILE_RE.fullmatch(cleaned) and not re.fullmatch(r"[\d.]+", cleaned):
            found.append(Candidate(cleaned, start, end, "file"))
    return found


def _keyword_candidates(masked: str) -> list[Candidate]:
    found: list[Candidate] = []
    for match in _KEYWORD_RE.finditer(masked):
        cleaned, _ = _clean(match.group(1))
        if _is_name_word(cleaned):
            found.append(Candidate(cleaned, match.start(1), match.end(1), "keyword"))
    return found


def _known_candidates(masked: str, known_names: Sequence[str]) -> list[Candidate]:
    known = set(known_names)
    return [
        Candidate(cleaned, start, end, "known")
        for cleaned, _, start, end in _tokens(masked)
        if cleaned and cleaned in known and _is_name_word(cleaned)
    ]


def _merge(groups: Iterable[list[Candidate]]) -> list[Candidate]:
    """Une candidatos por prioridad; descarta repetidos y solapados con otros previos."""
    chosen: list[Candidate] = []
    for group in groups:
        for cand in group:
            if any(c.value == cand.value for c in chosen):
                continue
            if any(cand.start < c.end and c.start < cand.end for c in chosen):
                continue
            chosen.append(cand)
    return chosen


@dataclass(frozen=True)
class _Scan:
    candidates: list[Candidate]
    ambiguous: bool
    masked: str


def scan(text: str, exclude: Sequence[tuple[int, int]] = ()) -> _Scan:
    """Candidatos a nombre del §5, por prioridad (comillas, marcador, archivo, ruta, palabra clave)."""
    masked, quoted = _mask_quotes(text)
    for start, end in exclude:
        masked = masked[:start] + " " * (end - start) + masked[end:]
        quoted = [q for q in quoted if not (q.start < end and start < q.end)]
    marker, ambiguous = _marker_candidates(masked)
    tokens = _token_candidates(masked)
    files = [c for c in tokens if c.rule == "file"]
    paths = [c for c in tokens if c.rule == "path"]
    merged = _merge([quoted, marker, files, paths, _keyword_candidates(masked)])
    return _Scan(candidates=merged, ambiguous=ambiguous, masked=masked)


def extract_names(text: str) -> list[str]:
    """Nombres candidatos (en orden de prioridad). Util para pruebas y diagnostico."""
    return [c.value for c in scan(text).candidates]


def cd_special(text: str) -> str | None:
    """``".."`` (subir), ``"~"`` (directorio personal) o None."""
    norm = normalize(text)
    if _CD_PARENT_RE.search(norm):
        return ".."
    if _CD_HOME_RE.search(norm):
        return "~"
    return None


def _destination_after(text: str, masked: str, source: Candidate,
                       quoted: Sequence[Candidate]) -> str | None:
    """Destino en las formas ``X como Y``, ``X a Y``, ``X en Y``, ``X hacia Y``, ``X al directorio Y``."""
    rest = masked[source.end:]
    match = _DEST_RE.match(rest)
    if match is None:
        return None
    offset = source.end + match.end()
    for q in quoted:  # destino entre comillas
        if q.start == offset:
            return q.value
    token = _TOKEN_RE.match(masked, offset)
    if token is None:
        return None
    cleaned, _ = _clean(token.group())
    return cleaned if _is_name_word(cleaned) else None


def _location(text: str, masked: str, known_dirs: Sequence[str]) -> tuple[str | None, tuple[int, int] | None]:
    """Directorio donde crear: "en la carpeta X" / "dentro de X" (o "en X" si X es un directorio real)."""
    for match in _LOCATION_RE.finditer(masked):
        name, _ = _clean(match.group("name"))
        if not _is_name_word(name):
            continue
        has_keyword = match.group("kw") is not None
        if has_keyword or name in known_dirs or match.group(0).lower().startswith("dentro"):
            return name, (match.start(), match.end())
    return None, None


# ---------------------------------------------------------------------------
# Extraccion por intencion
# ---------------------------------------------------------------------------
def extract_operands(
    intent: str,
    text: str,
    *,
    known_names: Sequence[str] = (),
    known_dirs: Sequence[str] = (),
) -> OperandResult:
    """Operandos de ``intent`` en ``text``. ``known_*`` son nombres reales del directorio actual."""
    if intent in ("consultar_ubicacion", "limpiar_terminal"):
        return OperandResult()

    if intent in ("crear_directorio", "crear_archivo"):
        masked0, _ = _mask_quotes(text)
        location, span = _location(text, masked0, known_dirs)
        result = scan(text, exclude=[span] if span else ())
        values = [c.value for c in result.candidates]
        if location is not None and location in values:
            values.remove(location)
        return _single(intent, values, result.ambiguous, location=location)

    result = scan(text)
    candidates = result.candidates
    if not candidates and intent in _EXISTING_OPERAND and known_names:
        candidates = _merge([_known_candidates(result.masked, known_names)])
    if not candidates and intent == "listar_archivos" and not result.ambiguous:
        # "lista lo que hay en documento": el nombre tras "en" se valida contra el VFS
        # (si no existe, el tutor lo dice en vez de listar el directorio actual en silencio).
        location = _LOCATION_RE.search(result.masked)
        if location is not None:
            name, _ = _clean(location.group("name"))
            if _is_name_word(name):
                candidates = [Candidate(name, location.start("name"), location.end("name"), "location")]

    if intent == "cambiar_directorio":
        special = cd_special(text)
        if not candidates and not result.ambiguous and special is not None:
            return OperandResult(operands=(special,) if special == ".." else ())
        if candidates and special is not None and special == "..":
            # "sube a la carpeta X": no se sabe si subir o entrar en X
            return OperandResult(multiple=tuple(c.value for c in candidates) + ("..",))
        return _single(intent, [c.value for c in candidates], result.ambiguous)

    if intent == "listar_archivos":
        if result.ambiguous:
            return OperandResult(ambiguous_name=True)
        if len(candidates) > 1:
            return OperandResult(multiple=tuple(c.value for c in candidates))
        return OperandResult(operands=tuple(c.value for c in candidates))

    if intent in _SINGLE_OPERAND:
        return _single(intent, [c.value for c in candidates], result.ambiguous)

    if intent in _TWO_OPERANDS:
        labels = MISSING_LABELS[intent]
        if result.ambiguous:
            return OperandResult(ambiguous_name=True, missing=())
        ordered = sorted(candidates, key=lambda c: c.start)
        if len(ordered) > 2:
            return OperandResult(multiple=tuple(c.value for c in ordered))
        if len(ordered) == 2:
            return OperandResult(operands=(ordered[0].value, ordered[1].value))
        if len(ordered) == 1:
            _, quoted = _mask_quotes(text)
            dest = _destination_after(text, result.masked, ordered[0], quoted)
            if dest is not None and dest != ordered[0].value:
                return OperandResult(operands=(ordered[0].value, dest))
            return OperandResult(operands=(ordered[0].value,), missing=labels[1:])
        return OperandResult(missing=labels)

    return OperandResult()


def _single(intent: str, values: list[str], ambiguous: bool,
            location: str | None = None) -> OperandResult:
    if ambiguous:
        return OperandResult(ambiguous_name=True, location=location)
    if len(values) > 1:
        return OperandResult(multiple=tuple(values), location=location)
    if not values:
        return OperandResult(missing=MISSING_LABELS.get(intent, ()), location=location)
    return OperandResult(operands=(values[0],), location=location)


# ---------------------------------------------------------------------------
# Construccion del comando
# ---------------------------------------------------------------------------
def quote_arg(arg: str) -> str:
    """Cita con comillas simples los nombres con espacios o caracteres especiales."""
    if arg and _SAFE_ARG_RE.fullmatch(arg) and not arg.startswith("-"):
        return arg
    if "'" not in arg:
        return f"'{arg}'"
    if '"' not in arg and "\\" not in arg and "$" not in arg and "`" not in arg:
        return f'"{arg}"'
    return "'" + arg.replace("'", "'\\''") + "'"


def build_command(name: str, operands: Sequence[str]) -> str | None:
    """``name`` + operandos citados. None si ``tokenize`` no reproduce exactamente los argumentos."""
    command = " ".join([name, *(quote_arg(op) for op in operands)])
    try:
        tokens = tokenize(command)
    except ValueError:
        return None
    if tokens != [name, *operands]:
        return None
    return command
