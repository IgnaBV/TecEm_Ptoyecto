"""Reglas de abstención del motor educativo (Fase 3).

El clasificador (TF-IDF + LogisticRegression) SIEMPRE reparte probabilidad entre
las 10 intenciones, también para "¿cómo hago una pizza?". Su probabilidad máxima
NO garantiza que la entrada pertenezca al dominio: por eso hay reglas previas
independientes del clasificador. Se aplican en este orden y gana la primera:

a. ``empty_input``    texto vacío o solo espacios.
b. ``invalid_input``  sin letras, demasiado largo, mayoría de símbolos o ningún
                      fragmento alfabético con aspecto de palabra (``asdkj!!@#``).
c. ``out_of_scope``   negación explícita de una acción ("no quiero borrar…"), o
                      cobertura de vocabulario baja: fracción de palabras de
                      contenido reconocidas por el vocabulario del TF-IDF ajustado.
d. ``ambiguous``      dos o más acciones distintas coordinadas ("crear y
                      eliminar") o margen top1 - top2 por debajo del umbral.
e. ``low_confidence`` probabilidad máxima por debajo del umbral.

Señal de dominio (cobertura)
----------------------------
Se toman las palabras "de contenido" de la frase normalizada: solo letras y fuera
de una lista corta de palabras funcionales (``STOPWORDS``); los nombres de archivo
y rutas (``notas.txt``, ``~/docs``) se excluyen porque es normal que sean nuevos.
Cada palabra puntúa 1 si está en el vocabulario de palabras del TF-IDF ajustado
y, si el vectorizador tiene parte ``char_wb``, al menos la fracción de sus
n-gramas de caracteres (longitud >= 3) presentes en ese vocabulario (así una
errata como "carpta" sigue contando). ``coverage`` es la media; sin palabras de
contenido vale 0. Es una heurística simple, no un detector de dominio fiable.

Los umbrales numéricos se eligen en ``train.py`` con probabilidades fuera de
muestra de train y un conjunto de calibración OOD propio; nunca con test.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline

from machine_learning.educational_model.preprocessing import normalize_text

REASONS = ("empty_input", "invalid_input", "out_of_scope", "ambiguous", "low_confidence")

MAX_CHARS = 300
MAX_SYMBOL_RATIO = 0.5
CHAR_GRAM_MIN_LEN = 3

# Palabras funcionales (ya normalizadas: minúsculas y sin tildes) que no cuentan
# para la cobertura de dominio. Se excluyen también muletillas de chat.
STOPWORDS: frozenset[str] = frozenset(
    """
    el la los las lo un una unos unas de del a al en y e o u ni que q con sin por para pa
    mi mis tu tus su sus me te se le les nos os yo tu el ella usted ustedes
    este esta esto estos estas ese esa eso esos esas aqui ahi alli
    como cual cuales quien porfa plis please oye favor xq porque pq tb tambien ya muy mas
    """.split()
)

# Formas verbales (normalizadas) de cada acción del dominio, para detectar
# instrucciones con varias acciones coordinadas.
ACTION_FORMS: dict[str, frozenset[str]] = {
    "crear": frozenset("crear crea cree creo creame creeme hacer haz hazme genera generar generame anade anadir".split()),
    "eliminar": frozenset(
        "eliminar elimina elimine elimino borrar borra borre borro quitar quita quite suprimir suprime".split()
    ),
    "copiar": frozenset("copiar copia copie copio duplicar duplica duplique".split()),
    "mover": frozenset("mover mueve mueva muevo renombrar renombra renombre trasladar traslada".split()),
    "listar": frozenset("listar lista liste enumerar enumera".split()),
    "leer": frozenset("leer lee lea leo".split()),
    "limpiar": frozenset("limpiar limpia limpie limpio".split()),
    "navegar": frozenset("entrar entra entre navegar navega ir".split()),
}
_FORM_TO_ACTION: dict[str, str] = {form: action for action, forms in ACTION_FORMS.items() for form in forms}
COORDINATORS: frozenset[str] = frozenset("y e o u luego despues tambien ademas ni".split())

NEGATIONS: frozenset[str] = frozenset("no nunca jamas tampoco".split())
CLITICS: frozenset[str] = frozenset("me te lo la los las le les se nos".split())
# Verbos que, negados, expresan que el estudiante NO quiere hacer la acción.
NEGATED_TARGETS: frozenset[str] = frozenset(
    "quiero queria quisiera deseo necesito pienso voy vayas debo hay "
    "borres elimines quites crees hagas copies muevas toques ejecutes uses limpies entres leas listes "
    "cambies muestres abras".split()
) | frozenset(_FORM_TO_ACTION)

_VOWELS = set("aeiouy")
_ALPHA_SEGMENT = re.compile(r"[a-zñ]+")
_WORD_ONLY = re.compile(r"^[a-zñ]+$")


@dataclass(frozen=True)
class AbstentionThresholds:
    """Umbrales numéricos (las reglas a, b y las léxicas de c/d no tienen umbral)."""

    min_coverage: float
    min_margin: float
    min_confidence: float

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


@dataclass
class TextSignals:
    normalized: str
    pre_reason: str | None  # empty_input / invalid_input / None
    negation: bool = False
    multi_action: bool = False
    actions: tuple[str, ...] = ()
    coverage: float = 0.0
    content_tokens: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Vocabulario del vectorizador ajustado
# ---------------------------------------------------------------------------


@dataclass
class VocabularyView:
    """Analizadores y vocabularios de las partes TF-IDF de un pipeline ajustado."""

    word_vocab: list[set[str]]
    char_parts: list[tuple[Any, set[str]]]

    @classmethod
    def from_pipeline(cls, pipeline: Pipeline) -> "VocabularyView":
        vec = pipeline.named_steps["tfidf"]
        parts: list[TfidfVectorizer] = (
            [t for _, t in vec.transformer_list] if isinstance(vec, FeatureUnion) else [vec]
        )
        word_vocab: list[set[str]] = []
        char_parts: list[tuple[Any, set[str]]] = []
        for part in parts:
            vocab = set(part.vocabulary_)
            if part.analyzer == "word":
                word_vocab.append({t for t in vocab if " " not in t})
            else:
                char_parts.append((part.build_analyzer(), vocab))
        return cls(word_vocab=word_vocab, char_parts=char_parts)

    def token_score(self, token: str) -> float:
        score = 0.0
        if any(token in vocab for vocab in self.word_vocab):
            return 1.0
        for analyzer, vocab in self.char_parts:
            grams = [g for g in analyzer(token) if len(g) >= CHAR_GRAM_MIN_LEN]
            if grams:
                score = max(score, sum(g in vocab for g in grams) / len(grams))
        return score


# ---------------------------------------------------------------------------
# Señales del texto
# ---------------------------------------------------------------------------


def _looks_like_word(segment: str) -> bool:
    if len(segment) < 2 or len(segment) > 25:
        return False
    if len(segment) <= 3:
        return True
    vowels = sum(ch in _VOWELS for ch in segment)
    run = longest = 0
    for ch in segment:
        run = 0 if ch in _VOWELS else run + 1
        longest = max(longest, run)
    return vowels / len(segment) >= 0.25 and longest <= 4


def invalid_reason(text: str) -> str | None:
    """Reglas a y b. Devuelve ``empty_input``, ``invalid_input`` o ``None``."""
    if text is None or not str(text).strip():
        return "empty_input"
    raw = str(text).strip()
    if len(raw) > MAX_CHARS:
        return "invalid_input"
    if not any(ch.isalpha() for ch in raw):
        return "invalid_input"
    visible = [ch for ch in raw if not ch.isspace()]
    symbols = sum(not ch.isalnum() for ch in visible)
    if symbols / len(visible) > MAX_SYMBOL_RATIO:
        return "invalid_input"
    segments = _ALPHA_SEGMENT.findall(normalize_text(raw))
    if not any(_looks_like_word(s) for s in segments):
        return "invalid_input"
    return None


def has_explicit_negation(tokens: Sequence[str]) -> bool:
    """"no quiero borrar", "no lo borres", "nunca elimines"… pero no "ya no lo necesito"."""
    for i, tok in enumerate(tokens):
        if tok not in NEGATIONS or (i > 0 and tokens[i - 1] == "ya"):
            continue
        j = i + 1
        while j < len(tokens) and j - i <= 2 and tokens[j] in CLITICS:
            j += 1
        if j < len(tokens) and tokens[j] in NEGATED_TARGETS:
            return True
    return False


_ENCLITIC = re.compile(r"(?:me|te|se|nos)?(?:lo|la|los|las|le|les)$|(?:me|te|nos)$")


def action_of(token: str) -> str | None:
    """Acción del dominio de una forma verbal, también con pronombre enclítico ("bórralo")."""
    if token in _FORM_TO_ACTION:
        return _FORM_TO_ACTION[token]
    stripped = _ENCLITIC.sub("", token)
    if stripped != token and len(stripped) >= 2:
        return _FORM_TO_ACTION.get(stripped)
    return None


def coordinated_actions(tokens: Sequence[str]) -> tuple[str, ...]:
    """Acciones distintas unidas por un coordinador ("crear y eliminar")."""
    positions = [(i, a) for i, t in enumerate(tokens) if (a := action_of(t)) is not None]
    found: list[str] = []
    for (i, a), (j, b) in zip(positions, positions[1:]):
        if a != b and any(t in COORDINATORS for t in tokens[i + 1 : j]):
            for act in (a, b):
                if act not in found:
                    found.append(act)
    return tuple(found)


def text_signals(text: str, vocab: VocabularyView) -> TextSignals:
    pre = invalid_reason(text)
    normalized = normalize_text(text) if pre != "empty_input" else ""
    if pre is not None:
        return TextSignals(normalized=normalized, pre_reason=pre)
    tokens = normalized.split()
    content = tuple(t for t in tokens if _WORD_ONLY.match(t) and t not in STOPWORDS)
    coverage = float(np.mean([vocab.token_score(t) for t in content])) if content else 0.0
    actions = coordinated_actions(tokens)
    return TextSignals(
        normalized=normalized,
        pre_reason=None,
        negation=has_explicit_negation(tokens),
        multi_action=len(actions) >= 2,
        actions=actions,
        coverage=coverage,
        content_tokens=content,
    )


def top2(proba: np.ndarray) -> tuple[float, float]:
    ordered = np.sort(np.asarray(proba, dtype=float))[::-1]
    return float(ordered[0]), float(ordered[1]) if len(ordered) > 1 else 0.0


def decide(signals: TextSignals, proba: np.ndarray | None, thr: AbstentionThresholds) -> str | None:
    """Aplica las reglas a-e en orden. Devuelve la razón de abstención o ``None``."""
    if signals.pre_reason is not None:
        return signals.pre_reason
    if signals.negation or signals.coverage < thr.min_coverage:
        return "out_of_scope"
    if proba is None:
        raise ValueError("Se necesitan probabilidades para las reglas d y e")
    p1, p2 = top2(proba)
    if signals.multi_action or (p1 - p2) < thr.min_margin:
        return "ambiguous"
    if p1 < thr.min_confidence:
        return "low_confidence"
    return None


MESSAGES: dict[str, str] = {
    "empty_input": "Escribe una instrucción, por ejemplo: «quiero crear una carpeta».",
    "invalid_input": "No he entendido el texto. Escribe una instrucción en español sobre la terminal de Linux.",
    "out_of_scope": (
        "Esta petición no parece una de las acciones de terminal que conozco (crear, listar, mover, copiar, "
        "borrar o leer archivos, cambiar de carpeta, ver la ubicación o limpiar la pantalla), o expresa que "
        "no quieres hacerla. No te recomiendo ningún comando."
    ),
    "ambiguous": (
        "Tu instrucción es ambigua o mezcla varias acciones. Pide una sola acción cada vez para que pueda "
        "recomendarte el comando adecuado."
    ),
    "low_confidence": (
        "No estoy lo bastante seguro de qué comando necesitas. Prueba a reformular la instrucción con más detalle."
    ),
}
