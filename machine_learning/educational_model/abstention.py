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

Fase 3.1 (v2): ``text_signals(..., rules="v2")`` amplía la negación y la
multiacción y añade la señal ``unsupported`` (tareas de terminal no cubiertas →
``out_of_scope``); ``decide`` admite un umbral de confianza por clase y
``abstention_message(..., version="v2")`` pide aclaración. Con los valores por
defecto (``rules="v1"``, mensajes v1) el comportamiento es exactamente el de la v1:
``EducationalPredictor`` los usa cuando faltan en los metadatos.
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
    unsupported: bool = False  # solo reglas v2: tarea de terminal no soportada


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


# ---------------------------------------------------------------------------
# Reglas léxicas v2 (Fase 3.1)
# ---------------------------------------------------------------------------
# Las reglas v1 (arriba) NO cambian: un artefacto sin ``rules_version`` en sus
# metadatos (la v1) sigue usándolas. Las v2 amplían las listas con formas
# verbales y estructuras GENERALES del español (no frases concretas de ningún
# conjunto de datos):
#   * negación: más formas de imperativo negativo / subjuntivo ("no renombres",
#     "no dupliques"), "tampoco", "ni", perífrasis ("no hace falta que…", "no es
#     necesario…", "no tengo que…") y una excepción para verbos de conocimiento
#     o capacidad ("no sé borrar…", "no puedo entrar…"), que piden ayuda;
#   * multiacción: más verbos por acción, más coordinadores ("luego",
#     "entonces", "antes"…) y comas/punto y coma como separador de cláusulas;
#   * tareas de terminal NO soportadas (instalar, permisos, procesos, buscar,
#     comprimir, red, usuarios…): lexicón genérico de raíces → ``out_of_scope``.

RULES_V1 = "v1"
RULES_V2 = "v2"
RULES_VERSIONS = (RULES_V1, RULES_V2)

ACTION_FORMS_V2: dict[str, frozenset[str]] = {
    action: forms | extra
    for action, forms, extra in (
        ("crear", ACTION_FORMS["crear"], frozenset("crea cree crees creemos creen haga hagas generes genere anada anadas fabrica fabricar".split())),
        ("eliminar", ACTION_FORMS["eliminar"], frozenset("elimines borres quites suprimas suprima suprimo".split())),
        ("copiar", ACTION_FORMS["copiar"], frozenset("copies dupliques duplico respaldar respalda respaldes".split())),
        ("mover", ACTION_FORMS["mover"], frozenset("muevas renombres renombro traslades traslado trasladar".split())),
        ("listar", ACTION_FORMS["listar"], frozenset("listes listo enumeres enumere".split())),
        ("leer", ACTION_FORMS["leer"], frozenset("leas".split())),
        ("limpiar", ACTION_FORMS["limpiar"], frozenset("limpies despejar despeja despeje despejes".split())),
        ("navegar", ACTION_FORMS["navegar"], frozenset("entres entro navegues navego vayas situar situa situe".split())),
    )
}
_FORM_TO_ACTION_V2: dict[str, str] = {form: action for action, forms in ACTION_FORMS_V2.items() for form in forms}
CLAUSE_SEPARATOR = re.compile(r"[,;]")
COORDINATORS_V2: frozenset[str] = COORDINATORS | frozenset("entonces antes seguidamente finalmente".split())

NEGATIONS_V2: frozenset[str] = NEGATIONS | frozenset({"ni"})
# Formas que, tras una negación, expresan que NO se quiere hacer la acción.
NEGATED_TARGETS_V2: frozenset[str] = (
    NEGATED_TARGETS
    | frozenset(_FORM_TO_ACTION_V2)
    | frozenset(
        "quieras quiera pretendo intento intentes ocurra hace hagas toques ejecutes uses cargues tires "
        "pases lleves metas saques abras muestres ensenes cambies vayas pienses".split()
    )
)
# Pares "verbo + complemento" tras la negación: "no es necesario", "no tengo que"…
NEGATED_PAIRS_V2: frozenset[tuple[str, str]] = frozenset(
    {("es", "necesario"), ("es", "preciso"), ("tengo", "que"), ("tienes", "que"), ("hay", "que"), ("hace", "falta")}
)
# Verbos de conocimiento/capacidad: "no sé borrar…", "no puedo entrar…" piden ayuda, no niegan la acción.
KNOWLEDGE_VERBS_V2: frozenset[str] = frozenset(
    "sabia sabemos recuerdo acuerdo entiendo consigo puedo podia logro encuentro funciona".split()
)
# "no sé cómo…", "no sé borrar…": "se" es "sé" (saber) si va seguido de un
# interrogativo o de un infinitivo; si no, es un pronombre ("no se lo borres").
_INTERROGATIVES: frozenset[str] = frozenset("como donde que cual cuales si cuando".split())
_INFINITIVE = re.compile(r"^[a-zñ]{2,}(?:ar|er|ir)$")

# Tareas de terminal que el tutor NO cubre (administración del sistema, red,
# procesos, búsqueda y manipulación de texto, edición…). Lexicón genérico,
# escrito a partir de conocimiento general de Linux y no de frases concretas.
# Raíces (prefijos de palabras normalizadas) y palabras exactas (las cortas).
UNSUPPORTED_PREFIXES_V2: tuple[str, ...] = tuple(
    """
    desinstal permis chmod chown propietari sudo contrase password
    proceso procesos paquete actualiz upgrade kernel reinici apag
    servicio daemon ssh wifi conexion conect internet wget curl
    comprim descomprim grep diferenci simbolic historial
    """.split()
)
UNSUPPORTED_WORDS_V2: frozenset[str] = frozenset(
    """
    instala instalar instalo instale instalame instalacion
    descarga descargar descargame descargues descargo
    ordena ordenar ordename
    root apt cron ping ip red zip tar kill ram cpu nano vim emacs edita editar edito
    busca buscar busques buscame
    cuenta contar cuentame
    memoria disco enlace usuario usuarios
    """.split()
)
_NOUNS_OK_AS_COMPLEMENT: frozenset[str] = frozenset("usuario usuarios".split())
# "un archivo que no necesito": la negación pertenece a una oración de relativo
# que describe el objeto, no niega la acción pedida.
_RELATIVE_WANT_VERBS: frozenset[str] = frozenset("necesito necesitamos quiero queria uso usamos utilizo sirve sirven vale valen".split())


def action_of_v2(token: str) -> str | None:
    if token in _FORM_TO_ACTION_V2:
        return _FORM_TO_ACTION_V2[token]
    stripped = _ENCLITIC.sub("", token)
    if stripped != token and len(stripped) >= 2:
        return _FORM_TO_ACTION_V2.get(stripped)
    return None


def has_explicit_negation_v2(tokens: Sequence[str]) -> bool:
    """Negación v2: más formas negadas, perífrasis y excepción de verbos de conocimiento."""
    for i, tok in enumerate(tokens):
        if tok not in NEGATIONS_V2 or (i > 0 and tokens[i - 1] == "ya"):
            continue
        if i + 1 < len(tokens) and tokens[i + 1] == "se" and i + 2 < len(tokens):
            after = tokens[i + 2]
            if after in _INTERROGATIVES or (_INFINITIVE.match(after) and after not in CLITICS):
                continue  # "no sé cómo…", "no sé borrar…"
        j = i + 1
        while j < len(tokens) and j - i <= 3 and tokens[j] in CLITICS:
            j += 1
        if j >= len(tokens):
            continue
        nxt = tokens[j]
        if nxt in KNOWLEDGE_VERBS_V2:
            continue
        if i > 0 and tokens[i - 1] == "que" and nxt in _RELATIVE_WANT_VERBS:
            continue
        pair = (nxt, tokens[j + 1]) if j + 1 < len(tokens) else None
        if pair in NEGATED_PAIRS_V2:
            return True
        if nxt in NEGATED_TARGETS_V2 or action_of_v2(nxt) is not None:
            return True
    return False


def coordinated_actions_v2(tokens: Sequence[str]) -> tuple[str, ...]:
    """Como ``coordinated_actions`` con más verbos y coordinadores (``tokens`` ya incluye "y" por cada coma)."""
    positions = [(i, a) for i, t in enumerate(tokens) if (a := action_of_v2(t)) is not None]
    found: list[str] = []
    for (i, a), (j, b) in zip(positions, positions[1:]):
        if a != b and any(t in COORDINATORS_V2 for t in tokens[i + 1 : j]):
            for act in (a, b):
                if act not in found:
                    found.append(act)
    return tuple(found)


def unsupported_terms_v2(tokens: Sequence[str]) -> tuple[str, ...]:
    hits = []
    for k, t in enumerate(tokens):
        if not _WORD_ONLY.match(t):
            continue
        if t in _NOUNS_OK_AS_COMPLEMENT and k > 0 and tokens[k - 1] in ("de", "del"):
            continue  # "directorio de usuario" (= HOME) sí es del dominio
        if t in UNSUPPORTED_WORDS_V2 or any(t.startswith(p) for p in UNSUPPORTED_PREFIXES_V2):
            hits.append(t)
    return tuple(hits)


def text_signals(text: str, vocab: VocabularyView, rules: str = RULES_V1) -> TextSignals:
    """Señales del texto. ``rules="v1"`` reproduce exactamente el comportamiento de la v1."""
    if rules not in RULES_VERSIONS:
        raise ValueError(f"rules desconocidas: {rules!r}")
    pre = invalid_reason(text)
    normalized = normalize_text(text) if pre != "empty_input" else ""
    if pre is not None:
        return TextSignals(normalized=normalized, pre_reason=pre)
    tokens = normalized.split()
    content = tuple(t for t in tokens if _WORD_ONLY.match(t) and t not in STOPWORDS)
    coverage = float(np.mean([vocab.token_score(t) for t in content])) if content else 0.0
    if rules == RULES_V1:
        actions = coordinated_actions(tokens)
        negation = has_explicit_negation(tokens)
        unsupported = False
    else:
        clause_tokens = normalize_text(CLAUSE_SEPARATOR.sub(" y ", str(text))).split()
        actions = coordinated_actions_v2(clause_tokens)
        negation = has_explicit_negation_v2(tokens)
        unsupported = bool(unsupported_terms_v2(tokens))
    return TextSignals(
        normalized=normalized,
        pre_reason=None,
        negation=negation,
        multi_action=len(actions) >= 2,
        actions=actions,
        coverage=coverage,
        content_tokens=content,
        unsupported=unsupported,
    )


def top2(proba: np.ndarray) -> tuple[float, float]:
    ordered = np.sort(np.asarray(proba, dtype=float))[::-1]
    return float(ordered[0]), float(ordered[1]) if len(ordered) > 1 else 0.0


def decide(
    signals: TextSignals,
    proba: np.ndarray | None,
    thr: AbstentionThresholds,
    min_confidence_by_class: dict[str, float] | None = None,
    classes: Sequence[str] | None = None,
) -> str | None:
    """Aplica las reglas a-e en orden. Devuelve la razón de abstención o ``None``.

    ``min_confidence_by_class`` (opcional, v2) sustituye ``min_confidence`` para
    la clase más probable; sin él el comportamiento es el de la v1.
    """
    if signals.pre_reason is not None:
        return signals.pre_reason
    if signals.negation or signals.unsupported or signals.coverage < thr.min_coverage:
        return "out_of_scope"
    if proba is None:
        raise ValueError("Se necesitan probabilidades para las reglas d y e")
    p1, p2 = top2(proba)
    if signals.multi_action or (p1 - p2) < thr.min_margin:
        return "ambiguous"
    min_conf = thr.min_confidence
    if min_confidence_by_class and classes is not None:
        top = str(classes[int(np.argmax(proba))])
        min_conf = float(min_confidence_by_class.get(top, min_conf))
    if p1 < min_conf:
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


# ---------------------------------------------------------------------------
# Mensajes v2: piden aclaración o dicen que no se puede recomendar con confianza
# ---------------------------------------------------------------------------

MESSAGES_V1 = "v1"
MESSAGES_V2 = "v2"

_ACTION_LABELS: dict[str, str] = {
    "crear": "crear",
    "eliminar": "borrar",
    "copiar": "copiar",
    "mover": "mover o renombrar",
    "listar": "listar",
    "leer": "leer",
    "limpiar": "limpiar la pantalla",
    "navegar": "cambiar de carpeta",
}
_DOMAIN_HINT = (
    "crear, listar, mover, copiar, borrar o leer archivos, cambiar de carpeta, ver en qué carpeta estás "
    "o limpiar la pantalla"
)

MESSAGES_V2_TEXT: dict[str, str] = {
    "empty_input": MESSAGES["empty_input"],
    "invalid_input": MESSAGES["invalid_input"],
    "out_of_scope": (
        "No puedo recomendarte un comando para esto: no parece una de las acciones de terminal que conozco "
        f"({_DOMAIN_HINT}). ¿Puedes escribir qué quieres hacer con tus archivos o carpetas?"
    ),
    "out_of_scope_negation": (
        "Entiendo que NO quieres hacer esa acción, así que no te recomiendo ningún comando. "
        "Si querías hacer otra cosa, escríbela en positivo (por ejemplo: «quiero copiar notas.txt»)."
    ),
    "out_of_scope_unsupported": (
        "Esa tarea de terminal queda fuera de lo que sé recomendar ahora mismo, así que no te propongo ningún "
        f"comando para no darte uno incorrecto. Puedo ayudarte a {_DOMAIN_HINT}."
    ),
    "ambiguous": (
        "Tu instrucción no está clara: podría corresponder a {options}. ¿Puedes aclarar qué quieres hacer "
        "exactamente y si se trata de un archivo o de una carpeta?"
    ),
    "ambiguous_multi": (
        "Tu instrucción mezcla varias acciones ({actions}). ¿Cuál quieres hacer primero? Pídemelas de una en una "
        "y te recomiendo el comando de cada una."
    ),
    "low_confidence": (
        "No puedo recomendarte un comando con suficiente confianza. ¿Puedes reformular la instrucción indicando "
        "la acción (crear, borrar, copiar, mover, ver…) y sobre qué archivo o carpeta?"
    ),
}


def abstention_message(
    reason: str,
    signals: TextSignals | None = None,
    candidate_descriptions: Sequence[str] = (),
    version: str = MESSAGES_V1,
) -> str:
    """Mensaje para el estudiante. ``version="v1"`` devuelve los textos de la v1 sin cambios."""
    if version != MESSAGES_V2:
        return MESSAGES[reason]
    if reason == "out_of_scope" and signals is not None:
        if signals.negation:
            return MESSAGES_V2_TEXT["out_of_scope_negation"]
        if signals.unsupported:
            return MESSAGES_V2_TEXT["out_of_scope_unsupported"]
    if reason == "ambiguous":
        if signals is not None and signals.multi_action and signals.actions:
            labels = [_ACTION_LABELS.get(a, a) for a in signals.actions]
            actions = ", ".join(labels[:-1]) + " y " + labels[-1] if len(labels) > 1 else labels[0]
            return MESSAGES_V2_TEXT["ambiguous_multi"].format(actions=actions)
        if len(candidate_descriptions) >= 2:
            options = f"{candidate_descriptions[0]} o {candidate_descriptions[1]}"
            return MESSAGES_V2_TEXT["ambiguous"].format(options=options)
        return MESSAGES_V2_TEXT["ambiguous"].format(options="varias acciones")
    return MESSAGES_V2_TEXT[reason]
