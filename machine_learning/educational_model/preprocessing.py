"""Preprocesamiento NLP del motor educativo (Fase 2).

Pipeline (``python -m machine_learning.educational_model.preprocessing`` desde la
raíz del repo):

1. Carga ``data/raw/commands.csv``.
2. Valida estructura, etiquetas y coherencia ``intent`` ↔ ``command``.
3. Elimina duplicados tras normalizar (conserva el primero).
4. Añade ``text_normalized`` (se conserva ``text`` original).
5. Divide train/test ≈ 80/20 por ``group_id`` estratificado por ``intent``.
6. Escribe ``data/processed/train.csv`` y ``test.csv`` y los reportes del
   dataset v2 en ``reports/versions/educational/2.0.0/educational_dataset_report.{json,md}``
   (la raíz de ``reports/`` corresponde al modelo activo; contrato Fase 3.1 §1).
7. Opcional (``--exclude-eval``): elimina de train los casi-duplicados de la
   evaluación independiente congelada (``data/evaluation/``). Por defecto no se
   lee la evaluación.

Fase 3.1: ``near_duplicate_pairs`` (igualdad tras normalizar o coseno TF-IDF de
caracteres 3-5 >= 0,90) es el criterio común de casi-duplicados. ``normalize_text``
no cambia: la referencian los pickles v1.

Aquí NO se entrena ningún clasificador. ``build_vectorizer`` devuelve
vectorizadores sin ajustar y ``evaluate_vectorizer_candidates`` solo calcula
estadísticas del propio vectorizador (vocabulario, sparsity, OOV), nunca
métricas de clasificación. La comparación de candidatos usa SOLO train (OOV por
validación cruzada por grupos, ``StratifiedGroupKFold`` de 5 pliegues); el OOV
sobre test que aparece en el reporte es descriptivo y no se usa para elegir.

Decisiones de normalización
---------------------------
* **Tildes**: se pliegan por defecto (``fold_accents=True``). El dataset incluye
  variantes escritas sin tildes (como escriben muchos estudiantes), así que
  "ubicación" y "ubicacion" deben ser el mismo término. La ``ñ`` se conserva
  por defecto (``keep_enye=True``) porque es una letra distinta, no un acento;
  ambas opciones son configurables.
* **Stopwords**: NO se eliminan. En instrucciones tan cortas, palabras como
  "no", "dónde", "qué", "en" o "a" cambian la intención ("¿dónde estoy?" →
  ``pwd``; "entra en la carpeta" → ``cd``). TF-IDF ya pondera a la baja los
  términos muy frecuentes.
* **Puntuación**: se eliminan los signos decorativos (``¿?¡!,;:`` comillas,
  paréntesis...) pero se conservan ``.``, ``/``, ``~``, ``-`` y ``_`` dentro de
  rutas y nombres (``notas.txt``, ``~/docs``, ``config-servidor``). El punto
  final de frase se elimina; tokens formados solo por puntos/barras (``..``,
  ``./``) se conservan.
"""

from __future__ import annotations

import argparse
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import FeatureUnion

from machine_learning.common.paths import EDUCATIONAL_PROCESSED_DIR, EDUCATIONAL_RAW, REPORTS_DIR
from machine_learning.common.reporting import (
    markdown_table,
    missing_values,
    value_counts,
    write_json,
    write_markdown,
)
from machine_learning.common.splitting import (
    DEFAULT_SEED,
    DEFAULT_TEST_SIZE,
    assert_no_group_leakage,
    shared_groups,
    stratified_group_split,
)

# ---------------------------------------------------------------------------
# Constantes del dominio
# ---------------------------------------------------------------------------

REQUIRED_COLUMNS: tuple[str, ...] = ("id", "text", "intent", "command", "source", "group_id")
TARGET_COLUMN = "intent"
TEXT_COLUMN = "text"
GROUP_COLUMN = "group_id"

INTENT_TO_COMMAND: dict[str, str] = {
    "crear_directorio": "mkdir",
    "crear_archivo": "touch",
    "listar_archivos": "ls",
    "cambiar_directorio": "cd",
    "consultar_ubicacion": "pwd",
    "eliminar_archivo": "rm",
    "copiar_archivo": "cp",
    "mover_archivo": "mv",
    "leer_archivo": "cat",
    "limpiar_terminal": "clear",
}
VALID_INTENTS: frozenset[str] = frozenset(INTENT_TO_COMMAND)
# v1: manual / synthetic_variation. v2 (Fase 3.1): authored_base / authored_variant.
SOURCES_V1: frozenset[str] = frozenset({"manual", "synthetic_variation"})
SOURCES_V2: frozenset[str] = frozenset({"authored_base", "authored_variant"})
VALID_SOURCES: frozenset[str] = SOURCES_V1 | SOURCES_V2
# Columnas opcionales reconocidas (no generan advertencia). ``base_id`` es nueva en la v2.
OPTIONAL_COLUMNS: tuple[str, ...] = ("base_id",)
BASE_COLUMN = "base_id"
DATASET_VERSION = "2.0.0"

# ---------------------------------------------------------------------------
# Normalización de texto
# ---------------------------------------------------------------------------

# Signos decorativos que nunca forman parte de un nombre de archivo o ruta.
_DECORATIVE_PUNCT = re.compile(r"[¿?¡!,;:\"'“”‘’«»()\[\]{}…<>|*]")
_WHITESPACE = re.compile(r"\s+")
_ONLY_PATH_SYMBOLS = re.compile(r"^[./~]+$")
_ONLY_SEPARATORS = re.compile(r"^[-_]+$")


def strip_accents(text: str, keep_enye: bool = True) -> str:
    """Elimina diacríticos (á→a, ü→u). Con ``keep_enye`` conserva ñ/Ñ."""
    if keep_enye:
        text = text.replace("ñ", "\x00").replace("Ñ", "\x01")
    decomposed = unicodedata.normalize("NFD", text)
    folded = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    folded = unicodedata.normalize("NFC", folded)
    if keep_enye:
        folded = folded.replace("\x00", "ñ").replace("\x01", "Ñ")
    return folded


def _clean_token(token: str) -> str:
    """Limpia un token conservando rutas y nombres de archivo."""
    if _ONLY_PATH_SYMBOLS.match(token):  # "..", ".", "./", "~", "/"
        return token
    if _ONLY_SEPARATORS.match(token):  # "-" o "_" sueltos usados como separador
        return ""
    # Punto(s) final(es) de frase: "notas.txt." -> "notas.txt", "proyectos." -> "proyectos"
    return token.rstrip(".")


def normalize_text(text: Any, fold_accents: bool = True, keep_enye: bool = True) -> str:
    """Normaliza una instrucción en español para TF-IDF.

    NFKC → minúsculas → (opcional) plegado de tildes → quitar puntuación
    decorativa → limpiar puntos finales sin romper nombres → colapsar espacios.
    No elimina stopwords.
    """
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    result = unicodedata.normalize("NFKC", str(text)).lower()
    if fold_accents:
        result = strip_accents(result, keep_enye=keep_enye)
    result = _DECORATIVE_PUNCT.sub(" ", result)
    tokens = (_clean_token(tok) for tok in _WHITESPACE.split(result))
    return " ".join(tok for tok in tokens if tok).strip()


def make_normalizer(fold_accents: bool = True, keep_enye: bool = True) -> Callable[[str], str]:
    """Devuelve ``normalize_text`` con la configuración fijada (picklable)."""
    if fold_accents and keep_enye:
        return normalize_text
    return partial(normalize_text, fold_accents=fold_accents, keep_enye=keep_enye)


# --- Fase 3.1 (v2): normalización con marcadores de nombres de archivo y rutas ---
# Función NUEVA: ``normalize_text`` no cambia porque la referencian los pickles v1.
# Los nombres concretos ("notas.txt", "~/docs/informe") no aportan nada a la
# intención y el modelo v1 los memorizaba; se sustituyen por dos marcadores
# neutros (sin n-gramas en común con palabras del español). Se conservan los
# tokens formados solo por ``.``, ``/`` y ``~`` (``..``, ``~``, ``../``), que sí
# indican intención (``cd ..``).
FILE_PLACEHOLDER = "__f__"
PATH_PLACEHOLDER = "__r__"
_FILE_TOKEN = re.compile(r"^\.?[\w\-]+(?:\.[\w\-]+)*\.[a-z0-9]{1,5}$|^\.[a-z][\w\-]*$")
_PATH_TOKEN = re.compile(r"[/~]")


def normalize_text_v2(text: Any) -> str:
    """``normalize_text`` + marcadores: archivo → ``__f__``, ruta → ``__r__`` (v2)."""
    out = []
    for tok in normalize_text(text).split():
        if _ONLY_PATH_SYMBOLS.match(tok):
            out.append(tok)
        elif _PATH_TOKEN.search(tok):
            out.append(PATH_PLACEHOLDER)
        elif _FILE_TOKEN.match(tok):
            out.append(FILE_PLACEHOLDER)
        else:
            out.append(tok)
    return " ".join(out)


NORMALIZERS: dict[str, Callable[[Any], str]] = {"v1": normalize_text, "v2_placeholders": normalize_text_v2}


# ---------------------------------------------------------------------------
# Validación y deduplicación
# ---------------------------------------------------------------------------


@dataclass
class ValidationResult:
    """Resultado de ``validate_dataset``. ``is_valid`` solo depende de ``errors``."""

    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {"is_valid": self.is_valid, **asdict(self)}


def validate_dataset(df: pd.DataFrame, strict: bool = False) -> ValidationResult:
    """Valida el dataset de instrucciones.

    Errores (bloquean el pipeline): columnas ausentes, textos vacíos/nulos,
    intents fuera del conjunto cerrado, ``command`` incoherente con ``intent``,
    ids nulos o repetidos, ``group_id`` nulos.
    Advertencias: duplicados exactos o tras normalizar (los resuelve
    ``remove_duplicates``), ``source`` no documentado, grupos con varios intents.

    No lanza excepciones salvo con ``strict=True`` y errores presentes.
    """
    result = ValidationResult()
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    extra_cols = [c for c in df.columns if c not in REQUIRED_COLUMNS and c not in OPTIONAL_COLUMNS]
    result.stats["n_rows"] = int(len(df))
    if missing_cols:
        result.errors.append(f"Faltan columnas requeridas: {missing_cols}")
    if extra_cols:
        result.warnings.append(f"Columnas no esperadas: {extra_cols}")

    if TEXT_COLUMN in df.columns:
        text = df[TEXT_COLUMN]
        empty_mask = text.isna() | (text.astype(str).str.strip() == "")
        n_empty = int(empty_mask.sum())
        result.stats["empty_texts"] = n_empty
        if n_empty:
            result.errors.append(f"{n_empty} textos vacíos o solo espacios (filas {list(df.index[empty_mask])[:10]})")

        n_exact = int(df.duplicated(subset=[TEXT_COLUMN]).sum())
        normalized = text.map(normalize_text)
        dup_norm_mask = normalized.duplicated() & ~empty_mask
        n_norm = int(dup_norm_mask.sum())
        result.stats["exact_duplicates"] = n_exact
        result.stats["normalized_duplicates"] = n_norm
        if n_exact:
            result.warnings.append(f"{n_exact} duplicados exactos de 'text'")
        if n_norm:
            examples = sorted(set(normalized[dup_norm_mask]))[:5]
            result.warnings.append(f"{n_norm} duplicados tras normalizar (p. ej. {examples})")

    if TARGET_COLUMN in df.columns:
        intents = df[TARGET_COLUMN]
        invalid = sorted({str(v) for v in intents if v not in VALID_INTENTS})
        result.stats["invalid_intents"] = invalid
        if invalid:
            result.errors.append(f"Intents no válidos: {invalid}")
        if "command" in df.columns:
            expected = intents.map(INTENT_TO_COMMAND)
            bad = df[expected.notna() & (df["command"] != expected)]
            result.stats["intent_command_mismatches"] = int(len(bad))
            if len(bad):
                pairs = sorted({(str(i), str(c)) for i, c in zip(bad[TARGET_COLUMN], bad["command"])})
                result.errors.append(f"{len(bad)} filas con command incoherente con intent: {pairs[:10]}")

    if "id" in df.columns:
        n_null_ids = int(df["id"].isna().sum())
        n_dup_ids = int(df["id"].dropna().duplicated().sum())
        result.stats["duplicate_ids"] = n_dup_ids
        if n_null_ids:
            result.errors.append(f"{n_null_ids} ids nulos")
        if n_dup_ids:
            result.errors.append(f"{n_dup_ids} ids repetidos")

    if GROUP_COLUMN in df.columns:
        n_null_groups = int(df[GROUP_COLUMN].isna().sum())
        if n_null_groups:
            result.errors.append(f"{n_null_groups} group_id nulos")
        if TARGET_COLUMN in df.columns:
            mixed = df.groupby(GROUP_COLUMN)[TARGET_COLUMN].nunique()
            mixed = sorted(map(str, mixed[mixed > 1].index))
            if mixed:
                result.warnings.append(f"group_id con varios intents: {mixed[:10]}")

    if "source" in df.columns:
        unknown = sorted({str(s) for s in df["source"].dropna() if s not in VALID_SOURCES})
        if unknown:
            result.warnings.append(f"Valores de source no documentados: {unknown}")

    if strict and result.errors:
        raise ValueError("Dataset inválido: " + "; ".join(result.errors))
    return result


def remove_duplicates(df: pd.DataFrame, text_col: str = TEXT_COLUMN) -> tuple[pd.DataFrame, int]:
    """Quita duplicados tras normalizar ``text_col`` conservando el primero.

    Devuelve ``(df_sin_duplicados, n_eliminados)``.
    """
    normalized = df[text_col].map(normalize_text)
    keep = ~normalized.duplicated(keep="first")
    removed = int((~keep).sum())
    return df.loc[keep].reset_index(drop=True), removed


# ---------------------------------------------------------------------------
# Casi-duplicados (Fase 3.1, contrato §2.1 y §2.2)
# ---------------------------------------------------------------------------

# Criterio del contrato: igualdad tras normalizar o coseno TF-IDF de caracteres
# (3-5) >= 0,90.
NEAR_DUPLICATE_THRESHOLD = 0.90
NEAR_DUPLICATE_NGRAMS: tuple[int, int] = (3, 5)


def char_similarity_matrix(
    texts_a: Iterable[Any],
    texts_b: Iterable[Any] | None = None,
    normalizer: Callable[[Any], str] = normalize_text,
) -> np.ndarray:
    """Matriz densa de cosenos TF-IDF de caracteres (3-5) entre ``texts_a`` y ``texts_b``.

    Los textos se normalizan antes. El IDF se ajusta sobre la unión de ambos
    conjuntos (es una medida de similitud, no un modelo). Dos textos idénticos
    tras normalizar valen 1 aunque sean demasiado cortos para tener n-gramas.
    """
    a = [normalizer(t) for t in texts_a]
    b = a if texts_b is None else [normalizer(t) for t in texts_b]
    if not a or not b:
        return np.zeros((len(a), len(b)))
    vec = TfidfVectorizer(analyzer="char", ngram_range=NEAR_DUPLICATE_NGRAMS, lowercase=False)
    corpus = a if texts_b is None else a + b
    if not any(len(t) >= NEAR_DUPLICATE_NGRAMS[0] for t in corpus):
        sim = np.zeros((len(a), len(b)))
    else:
        vec.fit(corpus)
        sim = (vec.transform(a) @ vec.transform(b).T).toarray()
    index_b: dict[str, list[int]] = {}
    for j, t in enumerate(b):
        index_b.setdefault(t, []).append(j)
    for i, t in enumerate(a):
        if t:
            for j in index_b.get(t, []):
                sim[i, j] = 1.0
    return sim


def near_duplicate_pairs(
    texts_a: Iterable[Any],
    texts_b: Iterable[Any] | None = None,
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
    normalizer: Callable[[Any], str] = normalize_text,
) -> list[tuple[int, int, float]]:
    """Pares ``(i, j, similitud)`` casi-duplicados entre ``texts_a`` y ``texts_b``.

    Casi-duplicado = iguales tras normalizar o coseno TF-IDF de caracteres 3-5
    >= ``threshold``. Sin ``texts_b`` compara ``texts_a`` consigo mismo y solo
    devuelve pares ``i < j``. Los índices son posiciones en las listas.
    """
    a = list(texts_a)
    sim = char_similarity_matrix(a, None if texts_b is None else list(texts_b), normalizer)
    if texts_b is None:
        sim = np.triu(sim, k=1)
    rows, cols = np.nonzero(sim >= threshold - 1e-12)
    return [(int(i), int(j), round(float(sim[i, j]), 4)) for i, j in zip(rows, cols)]


def drop_near_duplicates_of(
    df: pd.DataFrame,
    reference_texts: Iterable[Any],
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
    text_col: str = TEXT_COLUMN,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Quita de ``df`` las filas casi-duplicadas de algún texto de referencia.

    Devuelve ``(df_filtrado, filas_eliminadas)``. Nunca modifica la referencia.
    """
    df = df.reset_index(drop=True)
    pairs = near_duplicate_pairs(df[text_col].tolist(), list(reference_texts), threshold)
    drop = sorted({i for i, _, _ in pairs})
    mask = np.ones(len(df), dtype=bool)
    mask[drop] = False
    return df.loc[mask].reset_index(drop=True), df.loc[~mask].reset_index(drop=True)


def default_evaluation_paths() -> tuple[Path, Path]:
    """Rutas de la evaluación independiente congelada (contrato §2.2)."""
    from machine_learning.common.paths import EDUCATIONAL_EVALUATION_DIR

    return EDUCATIONAL_EVALUATION_DIR / "independent_eval.csv", EDUCATIONAL_EVALUATION_DIR / "ood_eval.csv"


def remove_evaluation_near_duplicates(
    train_df: pd.DataFrame,
    eval_paths: Iterable[Path] | None = None,
    threshold: float = NEAR_DUPLICATE_THRESHOLD,
    text_col: str = TEXT_COLUMN,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Elimina del ENTRENAMIENTO los casi-duplicados de la evaluación independiente.

    Solo actúa si los archivos existen; la evaluación nunca se modifica. Por
    diseño no devuelve ni imprime textos de la evaluación: solo conteos.
    Lo invoca ``run_pipeline(exclude_eval=True)`` (``--exclude-eval``), después
    de congelar la evaluación; no se ejecuta por defecto.
    """
    paths = [Path(p) for p in (eval_paths if eval_paths is not None else default_evaluation_paths())]
    existing = [p for p in paths if p.is_file()]
    info: dict[str, Any] = {
        "applied": bool(existing),
        "files": [p.name for p in existing],
        "missing_files": [p.name for p in paths if not p.is_file()],
        "threshold": threshold,
        "eval_rows": 0,
        "removed": 0,
        "removed_by_intent": {},
    }
    if not existing:
        return train_df.reset_index(drop=True), info
    eval_texts: list[str] = []
    for p in existing:
        frame = pd.read_csv(p, encoding="utf-8", keep_default_na=False)
        eval_texts += frame[text_col].astype(str).tolist()
    info["eval_rows"] = len(eval_texts)
    kept, dropped = drop_near_duplicates_of(train_df, eval_texts, threshold, text_col)
    info["removed"] = int(len(dropped))
    if TARGET_COLUMN in dropped.columns:
        info["removed_by_intent"] = value_counts(dropped[TARGET_COLUMN]) if len(dropped) else {}
    return kept, info


# ---------------------------------------------------------------------------
# Diversidad del dataset (reporte v2)
# ---------------------------------------------------------------------------


def diversity_metrics(df: pd.DataFrame, text_col: str = TEXT_COLUMN) -> dict[str, Any]:
    """Métricas descriptivas de diversidad léxica y de similitud."""
    norm = df[text_col].map(normalize_text).tolist()
    tokens = [t.split() for t in norm]
    unigrams = [w for ts in tokens for w in ts]
    bigrams = [(ts[i], ts[i + 1]) for ts in tokens for i in range(len(ts) - 1)]
    sim = char_similarity_matrix(norm, None, normalizer=lambda x: x)
    intents = df[TARGET_COLUMN].to_numpy()
    groups = df[GROUP_COLUMN].to_numpy()
    intra: dict[str, float] = {}
    max_cross_group: dict[str, float] = {}
    for intent in sorted(set(intents)):
        idx = np.where(intents == intent)[0]
        sub = sim[np.ix_(idx, idx)]
        iu = np.triu_indices(len(idx), k=1)
        intra[intent] = round(float(sub[iu].mean()), 4) if len(iu[0]) else 0.0
        diff = groups[idx][:, None] != groups[idx][None, :]
        cross = sub[diff]
        max_cross_group[intent] = round(float(cross.max()), 4) if cross.size else 0.0
    inter_mask = intents[:, None] != intents[None, :]
    return {
        "distinct_unigram_ratio": round(len(set(unigrams)) / len(unigrams), 4) if unigrams else 0.0,
        "distinct_bigram_ratio": round(len(set(bigrams)) / len(bigrams), 4) if bigrams else 0.0,
        "vocabulary_size_words": len(set(unigrams)),
        "mean_intra_intent_char_cosine": intra,
        "mean_intra_intent_char_cosine_overall": round(float(np.mean(list(intra.values()))), 4) if intra else 0.0,
        "mean_inter_intent_char_cosine": round(float(sim[inter_mask].mean()), 4) if inter_mask.any() else 0.0,
        "max_cross_group_char_cosine_same_intent": max_cross_group,
        "note": "Coseno TF-IDF de caracteres 3-5 sobre el texto normalizado. Menor similitud media intra-intent = más diversidad.",
    }


# ---------------------------------------------------------------------------
# Vectorizadores candidatos (sin ajustar)
# ---------------------------------------------------------------------------

# Tras normalize_text el texto ya no tiene puntuación decorativa: cualquier
# secuencia sin espacios es un token. Así se conservan palabras de una letra
# ("a", "y") y nombres como notas.txt o ~/docs, que el patrón por defecto de
# scikit-learn (\b\w\w+\b) partiría o descartaría.
WORD_TOKEN_PATTERN = r"(?u)[^\s]+"

VECTORIZER_CONFIGS: dict[str, dict[str, Any]] = {
    # Palabras y bigramas: capta expresiones como "donde estoy" o "nueva carpeta".
    "word_1_2": {"analyzer": "word", "ngram_range": (1, 2)},
    # N-gramas de caracteres dentro de cada palabra (con bordes). Un error como
    # "directoro" comparte la mayoría de sus 2-5-gramas con "directorio"
    # ("dir", "irec", "ecto", "ctor"...), así que su vector sigue siendo
    # cercano aunque la palabra completa no esté en el vocabulario.
    "char_wb_2_5": {"analyzer": "char_wb", "ngram_range": (2, 5)},
    # Unión de ambos espacios: semántica de palabras + robustez ortográfica.
    "word_char_union": {"union": ["word_1_2", "char_wb_2_5"]},
}


def _single_vectorizer(params: dict[str, Any], normalizer: Callable[[str], str]) -> TfidfVectorizer:
    kwargs: dict[str, Any] = {
        "analyzer": params["analyzer"],
        "ngram_range": tuple(params["ngram_range"]),
        "preprocessor": normalizer,
        "lowercase": False,  # normalize_text ya pasa a minúsculas
        "strip_accents": None,  # el plegado de tildes lo controla normalize_text
        "stop_words": None,  # decisión explícita: no eliminar stopwords
        "sublinear_tf": params.get("sublinear_tf", False),
        "min_df": params.get("min_df", 1),
    }
    if params["analyzer"] == "word":
        kwargs["token_pattern"] = WORD_TOKEN_PATTERN
    return TfidfVectorizer(**kwargs)


def build_vectorizer(
    config: str | dict[str, Any] = "word_char_union",
    fold_accents: bool = True,
    keep_enye: bool = True,
) -> TfidfVectorizer | FeatureUnion:
    """Construye un vectorizador TF-IDF **sin ajustar**.

    ``config`` es el nombre de una entrada de ``VECTORIZER_CONFIGS`` o un dict
    con ``analyzer`` y ``ngram_range`` (o ``union`` con nombres de configs).
    """
    params = VECTORIZER_CONFIGS[config] if isinstance(config, str) else config
    normalizer = make_normalizer(fold_accents=fold_accents, keep_enye=keep_enye)
    if "union" in params:
        parts = [(name, _single_vectorizer(VECTORIZER_CONFIGS[name], normalizer)) for name in params["union"]]
        return FeatureUnion(parts)
    return _single_vectorizer(params, normalizer)


def _vectorizer_parts(vectorizer: TfidfVectorizer | FeatureUnion) -> list[TfidfVectorizer]:
    if isinstance(vectorizer, FeatureUnion):
        return [t for _, t in vectorizer.transformer_list]
    return [vectorizer]


def _oov_stats(parts: list[TfidfVectorizer], texts: Iterable[str]) -> dict[str, Any]:
    """% de términos (ocurrencias y tipos) de ``texts`` fuera del vocabulario."""
    total = oov = 0
    types: set[tuple[int, str]] = set()
    oov_types: set[tuple[int, str]] = set()
    docs = list(texts)
    docs_fully_oov = 0
    for doc in docs:
        doc_total = doc_oov = 0
        for i, part in enumerate(parts):
            analyzer = part.build_analyzer()
            vocab = part.vocabulary_
            for term in analyzer(doc):
                doc_total += 1
                types.add((i, term))
                if term not in vocab:
                    doc_oov += 1
                    oov_types.add((i, term))
        total += doc_total
        oov += doc_oov
        if doc_total and doc_oov == doc_total:
            docs_fully_oov += 1
    return {
        "terms_total": total,
        "terms_oov": oov,
        "types_total": len(types),
        "types_oov": len(oov_types),
        "docs_total": len(docs),
        "docs_fully_oov": docs_fully_oov,
    }


# Validación cruzada por grupos DENTRO de train (selección de configuración).
CV_N_SPLITS = 5


def group_kfold_splits(
    train_df: pd.DataFrame,
    n_splits: int = CV_N_SPLITS,
    seed: int = DEFAULT_SEED,
    label_col: str = TARGET_COLUMN,
    group_col: str = GROUP_COLUMN,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Pliegues ``StratifiedGroupKFold(n_splits, shuffle=True, random_state=seed)``.

    Se aplica SOLO a train. Lanza ``ValueError`` si algún pliegue comparte
    grupos entre su parte de ajuste y su validación, o si a la validación le
    falta alguna clase presente en train.
    """
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    labels = set(train_df[label_col])
    folds = list(splitter.split(train_df, y=train_df[label_col], groups=train_df[group_col]))
    for k, (fit_idx, val_idx) in enumerate(folds):
        fit, val = train_df.iloc[fit_idx], train_df.iloc[val_idx]
        if set(fit[group_col]) & set(val[group_col]):
            raise ValueError(f"Pliegue {k}: grupos compartidos entre ajuste y validación")
        if set(val[label_col]) != labels:
            raise ValueError(f"Pliegue {k}: faltan clases en validación: {sorted(labels - set(val[label_col]))}")
    return folds


def _matrix_stats(vectorizer: TfidfVectorizer | FeatureUnion, texts: list[str]) -> dict[str, Any]:
    matrix = vectorizer.fit_transform(texts)
    parts = _vectorizer_parts(vectorizer)
    n_docs, n_features = matrix.shape
    nnz_per_doc = np.diff(matrix.tocsr().indptr)
    density = matrix.nnz / (n_docs * n_features) if n_docs and n_features else 0.0
    return {
        "vocabulary_size": int(sum(len(p.vocabulary_) for p in parts)),
        "train_docs": int(n_docs),
        "mean_nonzero_per_doc": round(float(nnz_per_doc.mean()), 2),
        "density_pct": round(100 * density, 4),
        "sparsity_pct": round(100 * (1 - density), 4),
    }


def evaluate_vectorizer_candidates(
    train_df: pd.DataFrame,
    configs: Iterable[str] | None = None,
    text_col: str = TEXT_COLUMN,
    n_splits: int = CV_N_SPLITS,
    seed: int = DEFAULT_SEED,
) -> list[dict[str, Any]]:
    """Compara configuraciones TF-IDF usando SOLO ``train_df``.

    A propósito no acepta el conjunto de test: la selección de configuración no
    debe ver test. Para cada candidato mide:

    * sobre todo train: tamaño de vocabulario y densidad/sparsity;
    * por validación cruzada por grupos dentro de train
      (``group_kfold_splits``: ``StratifiedGroupKFold`` 5 pliegues, semilla 42):
      se ajusta el vectorizador en la parte de ajuste de cada pliegue y se mide
      el % de términos de la validación fuera de vocabulario (OOV). Cada fila de
      train cae en validación exactamente una vez; las cifras se agregan sobre
      los 5 pliegues.

    No es entrenamiento: no hay clasificador ni métricas de clasificación y no
    se guarda nada.
    """
    names = list(configs) if configs is not None else list(VECTORIZER_CONFIGS)
    train_df = train_df.reset_index(drop=True)
    texts = train_df[text_col].astype(str).tolist()
    folds = group_kfold_splits(train_df, n_splits=n_splits, seed=seed)
    results: list[dict[str, Any]] = []
    for name in names:
        row: dict[str, Any] = {"config": name, **_matrix_stats(build_vectorizer(name), texts)}
        totals = {"terms_total": 0, "terms_oov": 0, "docs_total": 0, "docs_fully_oov": 0}
        type_pcts: list[float] = []
        for fit_idx, val_idx in folds:
            vectorizer = build_vectorizer(name)
            vectorizer.fit([texts[i] for i in fit_idx])
            stats = _oov_stats(_vectorizer_parts(vectorizer), [texts[i] for i in val_idx])
            for key in totals:
                totals[key] += stats[key]
            type_pcts.append(100 * stats["types_oov"] / stats["types_total"] if stats["types_total"] else 0.0)
        row.update(
            {
                "cv_n_splits": len(folds),
                "cv_oov_token_pct": round(100 * totals["terms_oov"] / totals["terms_total"], 2) if totals["terms_total"] else 0.0,
                "cv_oov_type_pct_mean": round(float(np.mean(type_pcts)), 2),
                "cv_docs_fully_oov": totals["docs_fully_oov"],
                "cv_docs_total": totals["docs_total"],
            }
        )
        results.append(row)
    return results


def describe_test_oov(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    configs: Iterable[str] | None = None,
    text_col: str = TEXT_COLUMN,
) -> list[dict[str, Any]]:
    """Cifra DESCRIPTIVA de OOV de test (vectorizador ajustado en todo train).

    Solo para el reporte; NO se usa para elegir configuración (eso lo hace
    ``evaluate_vectorizer_candidates`` con CV por grupos dentro de train).
    """
    names = list(configs) if configs is not None else list(VECTORIZER_CONFIGS)
    train_texts = train_df[text_col].astype(str).tolist()
    test_texts = test_df[text_col].astype(str).tolist()
    out: list[dict[str, Any]] = []
    for name in names:
        vectorizer = build_vectorizer(name)
        vectorizer.fit(train_texts)
        s = _oov_stats(_vectorizer_parts(vectorizer), test_texts)
        out.append(
            {
                "config": name,
                "test_oov_token_pct": round(100 * s["terms_oov"] / s["terms_total"], 2) if s["terms_total"] else 0.0,
                "test_oov_type_pct": round(100 * s["types_oov"] / s["types_total"], 2) if s["types_total"] else 0.0,
                "test_docs_fully_oov": s["docs_fully_oov"],
            }
        )
    return out


# ---------------------------------------------------------------------------
# División train/test
# ---------------------------------------------------------------------------


def split_dataset(
    df: pd.DataFrame,
    test_size: float = DEFAULT_TEST_SIZE,
    seed: int = DEFAULT_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """≈80/20 por ``group_id`` estratificado por ``intent`` (semilla 42).

    Lanza ``ValueError`` si algún ``group_id`` aparece en ambos conjuntos.
    """
    train, test = stratified_group_split(df, label_col=TARGET_COLUMN, group_col=GROUP_COLUMN, test_size=test_size, seed=seed)
    assert_no_group_leakage(train, test, GROUP_COLUMN)
    return train, test


# ---------------------------------------------------------------------------
# Reportes
# ---------------------------------------------------------------------------

PROVENANCE_NOTE = (
    "Todas las frases son redactadas para el proyecto RootQuest; ninguna procede de usuarios reales. "
    "Las filas con source='manual' son frases base escritas a mano en build_dataset.py. "
    "Las filas con source='synthetic_variation' son variantes generadas artificialmente "
    "(semilla 42) a partir de una frase base: sin tildes ni signos de apertura, uno o dos errores "
    "ortográficos realistas de estudiante (b/v, ll/y, c/s/z, h omitida, letra omitida o vecina del teclado) "
    "y, a veces, abreviaturas (\"q\", \"pa\") o cambio de registro (\"porfa\", \"oye\"). "
    "Cada variante comparte group_id con su frase base."
)

PROVENANCE_NOTE_V2 = (
    "Dataset v2 (Fase 3.1). Todas las frases están REDACTADAS PARA EL PROYECTO RootQuest por el desarrollador "
    "asistido por IA; NO son instrucciones de estudiantes reales. source='authored_base': frases base "
    "independientes escritas a mano en data/source/base_phrases_v2.txt (no son producto combinatorio de plantillas). "
    "source='authored_variant': variante derivada de forma determinista (build_dataset.py, semilla 42) de UNA base, "
    "con la que comparte group_id y base_id: errores ortográficos verosímiles (sin tildes, b/v, ll/y, c/s/z, h omitida, "
    "letra omitida), registro coloquial (\"porfa\", \"q\", \"pa\", \"oye\") o, en una minoría, otro nombre de archivo. "
    "Se excluyeron las frases iguales o casi-duplicadas (coseno TF-IDF de caracteres 3-5 >= 0,90) del test v1."
)

DEFAULT_REPORTS_DIR_V2 = REPORTS_DIR / "versions" / "educational" / DATASET_VERSION


def _length_stats(series: pd.Series) -> dict[str, Any]:
    chars = series.astype(str).str.len()
    words = series.astype(str).str.split().str.len()
    return {
        "chars": {"mean": round(float(chars.mean()), 2), "min": int(chars.min()), "max": int(chars.max())},
        "words": {"mean": round(float(words.mean()), 2), "min": int(words.min()), "max": int(words.max())},
    }


def build_report(
    raw: pd.DataFrame,
    dedup: pd.DataFrame,
    removed: int,
    validation: ValidationResult,
    train: pd.DataFrame,
    test: pd.DataFrame,
    candidates: list[dict[str, Any]],
    raw_path: Path,
    test_oov_descriptive: list[dict[str, Any]] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    leaked = shared_groups(train, test, GROUP_COLUMN)
    is_v2 = bool(set(dedup["source"]) & SOURCES_V2)
    intents = sorted(VALID_INTENTS)
    by_intent = {
        intent: {
            "total": int((dedup[TARGET_COLUMN] == intent).sum()),
            "train": int((train[TARGET_COLUMN] == intent).sum()),
            "test": int((test[TARGET_COLUMN] == intent).sum()),
        }
        for intent in intents
    }
    groups_by_intent = {
        intent: {
            "total": int(dedup.loc[dedup[TARGET_COLUMN] == intent, GROUP_COLUMN].nunique()),
            "train": int(train.loc[train[TARGET_COLUMN] == intent, GROUP_COLUMN].nunique()),
            "test": int(test.loc[test[TARGET_COLUMN] == intent, GROUP_COLUMN].nunique()),
        }
        for intent in intents
    }
    return {
        "dataset": "educational_model/commands",
        "raw_path": raw_path.name,
        "target_variable": TARGET_COLUMN,
        "text_column": TEXT_COLUMN,
        "intent_to_command": INTENT_TO_COMMAND,
        "records": {
            "raw": int(len(raw)),
            "after_dedup": int(len(dedup)),
            "removed_duplicates": removed,
            "train": int(len(train)),
            "test": int(len(test)),
            "test_fraction": round(len(test) / len(dedup), 4),
        },
        "distribution_by_intent": by_intent,
        "distribution_by_source": {
            "total": value_counts(dedup["source"]),
            "train": value_counts(train["source"]),
            "test": value_counts(test["source"]),
        },
        "missing_values": missing_values(raw),
        "duplicates_raw": {
            "exact": validation.stats.get("exact_duplicates"),
            "normalized": validation.stats.get("normalized_duplicates"),
        },
        "text_length_after_dedup": _length_stats(dedup[TEXT_COLUMN]),
        "groups": {
            "total": int(dedup[GROUP_COLUMN].nunique()),
            "train": int(train[GROUP_COLUMN].nunique()),
            "test": int(test[GROUP_COLUMN].nunique()),
            "by_intent": groups_by_intent,
            "shared_train_test": len(leaked),
            "leakage_check_passed": not leaked,
        },
        "split": {
            "method": "common.splitting.stratified_group_split (StratifiedGroupKFold)",
            "test_size": DEFAULT_TEST_SIZE,
            "seed": DEFAULT_SEED,
            "group_column": GROUP_COLUMN,
            "stratify_column": TARGET_COLUMN,
        },
        "validation": validation.to_dict(),
        "normalization": {
            "function": "preprocessing.normalize_text",
            "unicode": "NFKC",
            "lowercase": True,
            "fold_accents": True,
            "keep_enye": True,
            "stopwords_removed": False,
            "decorative_punctuation_removed": "¿?¡!,;: comillas paréntesis corchetes llaves …",
            "kept_in_tokens": ". / ~ - _",
        },
        "tfidf_candidates": {
            "note": (
                "Comparación de candidatos calculada SOLO con train: vocabulario y sparsity sobre todo train; "
                f"OOV por validación cruzada por grupos dentro de train (StratifiedGroupKFold, {CV_N_SPLITS} pliegues, "
                f"shuffle=True, semilla {DEFAULT_SEED}). El vectorizador no se guarda. Sin clasificador ni métricas de clasificación."
            ),
            "selection_data": "train (CV por grupos)",
            "results": candidates,
        },
        "test_oov_descriptive": {
            "note": (
                "DESCRIPTIVO: % de términos de test fuera del vocabulario de un vectorizador ajustado en todo train. "
                "No se usa para elegir configuración; test solo se usa en la evaluación final de la Fase 3."
            ),
            "used_for_selection": False,
            "results": test_oov_descriptive or [],
        },
        "provenance": PROVENANCE_NOTE_V2 if is_v2 else PROVENANCE_NOTE,
        "phase": (
            f"Fase 3.1: dataset v{DATASET_VERSION} listo; entrenamiento v2 en un trabajo posterior"
            if is_v2
            else "Fase 2: datos listos; entrenamiento en Fase 3"
        ),
        **(extra or {}),
    }


def render_markdown(report: dict[str, Any]) -> str:
    rec = report["records"]
    lines = [
        "# Reporte del dataset educativo (commands.csv)",
        "",
        f"> {report['phase']}. Variable objetivo: `{report['target_variable']}`. "
        "Este reporte solo contiene datos medidos sobre el dataset; no hay métricas de modelo.",
        "",
        "## Procedencia",
        "",
        report["provenance"],
        "",
        "## Registros",
        "",
        markdown_table(
            ["Raw", "Tras deduplicar", "Duplicados eliminados", "Train", "Test", "% test"],
            [[rec["raw"], rec["after_dedup"], rec["removed_duplicates"], rec["train"], rec["test"], f"{100 * rec['test_fraction']:.1f} %"]],
        ),
        "",
        "## Distribución por intent",
        "",
        markdown_table(
            ["Intent", "Comando", "Total", "Train", "Test", "Grupos (train/test)"],
            [
                [
                    intent,
                    f"`{report['intent_to_command'][intent]}`",
                    c["total"],
                    c["train"],
                    c["test"],
                    f"{report['groups']['by_intent'][intent]['total']} ({report['groups']['by_intent'][intent]['train']}/{report['groups']['by_intent'][intent]['test']})",
                ]
                for intent, c in report["distribution_by_intent"].items()
            ],
        ),
        "",
        "## Distribución por source",
        "",
        markdown_table(
            ["Source", "Total", "Train", "Test"],
            [
                [s, n, report["distribution_by_source"]["train"].get(s, 0), report["distribution_by_source"]["test"].get(s, 0)]
                for s, n in report["distribution_by_source"]["total"].items()
            ],
        ),
        "",
        "## Valores ausentes y duplicados (raw)",
        "",
        markdown_table(["Columna", "Ausentes"], [[k, v] for k, v in report["missing_values"].items()]),
        "",
        f"- Duplicados exactos de `text`: {report['duplicates_raw']['exact']}",
        f"- Duplicados tras normalizar: {report['duplicates_raw']['normalized']}",
        "",
        "## Longitud del texto (tras deduplicar)",
        "",
        markdown_table(
            ["Medida", "Media", "Mín", "Máx"],
            [[unit, s["mean"], s["min"], s["max"]] for unit, s in report["text_length_after_dedup"].items()],
        ),
        "",
        "## Grupos y contaminación",
        "",
        f"- `group_id` distintos: {report['groups']['total']} (train {report['groups']['train']}, test {report['groups']['test']})",
        f"- Grupos compartidos entre train y test: **{report['groups']['shared_train_test']}**",
        f"- Verificación sin contaminación: {'OK' if report['groups']['leakage_check_passed'] else 'FALLA'}",
        f"- Método: {report['split']['method']}, test_size={report['split']['test_size']}, semilla={report['split']['seed']}",
        "",
        "## Validación",
        "",
        f"- Válido: {'sí' if report['validation']['is_valid'] else 'no'}",
        f"- Errores: {report['validation']['errors'] or 'ninguno'}",
        f"- Advertencias: {report['validation']['warnings'] or 'ninguna'}",
        "",
        "## Normalización",
        "",
        *[f"- {k}: {v}" for k, v in report["normalization"].items()],
        "",
        "## Candidatos TF-IDF (preparación Fase 3)",
        "",
        report["tfidf_candidates"]["note"],
        "",
    ]
    cand = report["tfidf_candidates"]["results"]
    headers = [
        "Config",
        "Vocabulario (train)",
        "No-ceros/doc",
        "Sparsity %",
        "OOV CV % (ocurrencias)",
        "OOV CV % (tipos, media)",
        "Docs validación 100 % OOV",
    ]
    rows = [
        [
            c["config"],
            c["vocabulary_size"],
            c["mean_nonzero_per_doc"],
            c["sparsity_pct"],
            c["cv_oov_token_pct"],
            c["cv_oov_type_pct_mean"],
            f"{c['cv_docs_fully_oov']}/{c['cv_docs_total']}",
        ]
        for c in cand
    ]
    lines.append(markdown_table(headers, rows))
    desc = report["test_oov_descriptive"]
    if desc["results"]:
        lines += [
            "",
            "### OOV sobre test (solo descriptivo)",
            "",
            desc["note"],
            "",
            markdown_table(
                ["Config", "OOV test % (ocurrencias)", "OOV test % (tipos)", "Docs test 100 % OOV"],
                [[d["config"], d["test_oov_token_pct"], d["test_oov_type_pct"], d["test_docs_fully_oov"]] for d in desc["results"]],
            ),
        ]
    lines += _render_v2_sections(report)
    return "\n".join(lines)


def _render_v2_sections(report: dict[str, Any]) -> list[str]:
    """Secciones propias del dataset v2 (bases, fugas con v1, diversidad, evaluación)."""
    out: list[str] = []
    bases = report.get("base_phrases")
    if bases:
        out += [
            "",
            "## Frases base y variantes (v2)",
            "",
            f"- Frases base independientes (`authored_base`): **{bases['total']}**; variantes (`authored_variant`): {bases['variants_total']}.",
            f"- Tipos de variante: {bases.get('variant_kinds') or 'n/d'}",
            "",
            markdown_table(
                ["Intent", "Bases", "Variantes", "Filas"],
                [[i, c["bases"], c["variants"], c["rows"]] for i, c in bases["by_intent"].items()],
            ),
        ]
    build = report.get("build")
    if build:
        v1 = build.get("v1_test_leakage", {})
        out += [
            "",
            "## Prevención de fugas con el test v1",
            "",
            f"- Referencia: `{v1.get('reference')}` ({v1.get('reference_rows')} frases). Criterio: igualdad tras normalizar "
            f"o coseno TF-IDF de caracteres 3-5 ≥ {v1.get('threshold')}.",
            f"- Filas candidatas eliminadas por ser casi-duplicadas del test v1: **{v1.get('removed_total')}** "
            f"(bases {v1.get('removed_bases')}, variantes {v1.get('removed_variants')}).",
            f"- Variantes candidatas descartadas por ser casi-duplicadas de otro grupo del mismo dataset: "
            f"{build.get('variants_dropped_cross_group')}; por duplicado normalizado: {build.get('variants_dropped_duplicate')}.",
            f"- Comprobación final sobre el dataset: {report.get('v1_test_near_duplicates_final')} casi-duplicados con el test v1.",
        ]
    div = report.get("diversity")
    if div:
        out += [
            "",
            "## Diversidad",
            "",
            div["note"],
            "",
            f"- Proporción de unigramas distintos: {div['distinct_unigram_ratio']}; de bigramas distintos: {div['distinct_bigram_ratio']}; "
            f"vocabulario (palabras): {div['vocabulary_size_words']}.",
            f"- Similitud media intra-intent (todas las filas): {div['mean_intra_intent_char_cosine_overall']}; "
            f"inter-intent: {div['mean_inter_intent_char_cosine']}.",
        ]
        bdiv = report.get("diversity_bases_only")
        if bdiv:
            out.append(
                f"- Solo bases: unigramas distintos {bdiv['distinct_unigram_ratio']}, bigramas distintos {bdiv['distinct_bigram_ratio']}, "
                f"similitud media intra-intent {bdiv['mean_intra_intent_char_cosine_overall']}."
            )
        out += [
            "",
            markdown_table(
                ["Intent", "Coseno medio intra-intent", "Máx. coseno entre grupos distintos"],
                [
                    [i, v, div["max_cross_group_char_cosine_same_intent"].get(i)]
                    for i, v in div["mean_intra_intent_char_cosine"].items()
                ],
            ),
        ]
    ev = report.get("evaluation_exclusion")
    if ev is not None:
        out += [
            "",
            "## Exclusión de casi-duplicados de la evaluación independiente",
            "",
            f"- Aplicada: {'sí' if ev.get('applied') else 'no'} (paso reservado: `--exclude-eval`; solo conteos, nunca textos).",
            f"- Archivos: {ev.get('files') or 'ninguno'}; filas de evaluación: {ev.get('eval_rows')}; "
            f"filas de train eliminadas: {ev.get('removed')} {ev.get('removed_by_intent') or ''}",
        ]
    return out


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

PROCESSED_COLUMNS = ["id", "text", "text_normalized", "intent", "command", "source", "group_id"]
V1_TEST_FILE = EDUCATIONAL_PROCESSED_DIR.parent / "v1" / "processed" / "test.csv"


def _v2_extra(dedup: pd.DataFrame, raw_path: Path) -> dict[str, Any]:
    """Secciones del reporte propias del dataset v2 (bases, fugas v1, diversidad)."""
    import json

    extra: dict[str, Any] = {"dataset_version": DATASET_VERSION}
    bases = dedup[dedup["source"] == "authored_base"]
    variants = dedup[dedup["source"] == "authored_variant"]
    stats_path = raw_path.with_name(raw_path.stem + "_build_stats.json")
    build: dict[str, Any] = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.is_file() else {}
    extra["base_phrases"] = {
        "total": int(len(bases)),
        "variants_total": int(len(variants)),
        "variant_kinds": build.get("variant_kinds", {}),
        "by_intent": {
            intent: {
                "bases": int((bases[TARGET_COLUMN] == intent).sum()),
                "variants": int((variants[TARGET_COLUMN] == intent).sum()),
                "rows": int((dedup[TARGET_COLUMN] == intent).sum()),
            }
            for intent in sorted(VALID_INTENTS)
        },
    }
    if build:
        extra["build"] = build
    if V1_TEST_FILE.is_file():
        v1_test = pd.read_csv(V1_TEST_FILE, encoding="utf-8")
        extra["v1_test_near_duplicates_final"] = len(near_duplicate_pairs(dedup[TEXT_COLUMN], v1_test[TEXT_COLUMN]))
    extra["diversity"] = diversity_metrics(dedup)
    if len(bases):
        extra["diversity_bases_only"] = diversity_metrics(bases)
    return extra


def run_pipeline(
    raw_path: Path = EDUCATIONAL_RAW,
    processed_dir: Path = EDUCATIONAL_PROCESSED_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR_V2,
    exclude_eval: bool = False,
    eval_paths: Iterable[Path] | None = None,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo y devuelve el reporte (dict).

    Los reportes del dataset v2 van por defecto a
    ``reports/versions/educational/2.0.0/`` (la raíz de ``reports/`` es del modelo
    activo). Con ``exclude_eval=True`` se eliminan de train los casi-duplicados
    de la evaluación independiente (``remove_evaluation_near_duplicates``); por
    defecto NO se lee la evaluación.
    """
    raw = pd.read_csv(raw_path, encoding="utf-8")
    validation = validate_dataset(raw)
    if not validation.is_valid:
        raise ValueError("Dataset inválido: " + "; ".join(validation.errors))

    dedup, removed = remove_duplicates(raw)
    dedup = dedup.copy()
    dedup["text_normalized"] = dedup[TEXT_COLUMN].map(normalize_text)

    train, test = split_dataset(dedup)
    if set(train["id"]) & set(test["id"]):
        raise ValueError("Hay ids en train y test a la vez")

    eval_info: dict[str, Any] | None = None
    if exclude_eval:
        train, eval_info = remove_evaluation_near_duplicates(train, eval_paths)

    columns = PROCESSED_COLUMNS + [c for c in OPTIONAL_COLUMNS if c in dedup.columns]
    processed_dir.mkdir(parents=True, exist_ok=True)
    train[columns].to_csv(processed_dir / "train.csv", index=False, encoding="utf-8")
    test[columns].to_csv(processed_dir / "test.csv", index=False, encoding="utf-8")

    # Selección de configuración: SOLO train. El OOV de test es descriptivo.
    candidates = evaluate_vectorizer_candidates(train)
    test_oov = describe_test_oov(train, test)
    extra: dict[str, Any] = {}
    if set(dedup["source"]) & SOURCES_V2:
        extra = _v2_extra(dedup, raw_path)
        extra["evaluation_exclusion"] = eval_info or {
            "applied": False,
            "files": [],
            "eval_rows": 0,
            "removed": 0,
            "note": "no ejecutado (usar --exclude-eval tras congelar la evaluación)",
        }
    report = build_report(raw, dedup, removed, validation, train, test, candidates, raw_path, test_oov, extra)
    write_json(reports_dir / "educational_dataset_report.json", report)
    write_markdown(reports_dir / "educational_dataset_report.md", render_markdown(report))
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Preprocesa el dataset del motor educativo (v2, Fase 3.1).")
    parser.add_argument("--raw", type=Path, default=EDUCATIONAL_RAW)
    parser.add_argument("--processed-dir", type=Path, default=EDUCATIONAL_PROCESSED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR_V2)
    parser.add_argument(
        "--exclude-eval",
        action="store_true",
        help="Elimina de train los casi-duplicados de data/evaluation/ (solo tras congelar la evaluación).",
    )
    args = parser.parse_args(argv)
    report = run_pipeline(args.raw, args.processed_dir, args.reports_dir, exclude_eval=args.exclude_eval)
    if report.get("evaluation_exclusion", {}).get("applied"):
        ev = report["evaluation_exclusion"]
        print(f"Exclusión evaluación: {ev['eval_rows']} filas de evaluación, {ev['removed']} filas de train eliminadas")
    rec = report["records"]
    print(
        f"raw={rec['raw']} dedup={rec['after_dedup']} (eliminados {rec['removed_duplicates']}) "
        f"train={rec['train']} test={rec['test']} grupos={report['groups']['total']} "
        f"compartidos={report['groups']['shared_train_test']}"
    )
    for c in report["tfidf_candidates"]["results"]:
        print(f"  {c['config']}: vocab={c['vocabulary_size']} sparsity={c['sparsity_pct']}% oov_cv_train={c['cv_oov_token_pct']}%")
    print(f"Reportes en {args.reports_dir}")


if __name__ == "__main__":
    main()
