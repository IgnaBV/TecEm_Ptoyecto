"""Preprocesamiento NLP del motor educativo (Fase 2).

Pipeline (``python -m machine_learning.educational_model.preprocessing`` desde la
raíz del repo):

1. Carga ``data/raw/commands.csv``.
2. Valida estructura, etiquetas y coherencia ``intent`` ↔ ``command``.
3. Elimina duplicados tras normalizar (conserva el primero).
4. Añade ``text_normalized`` (se conserva ``text`` original).
5. Divide train/test ≈ 80/20 por ``group_id`` estratificado por ``intent``.
6. Escribe ``data/processed/train.csv`` y ``test.csv`` y los reportes
   ``reports/educational_dataset_report.{json,md}``.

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
VALID_SOURCES: frozenset[str] = frozenset({"manual", "synthetic_variation"})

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
    extra_cols = [c for c in df.columns if c not in REQUIRED_COLUMNS]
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
) -> dict[str, Any]:
    leaked = shared_groups(train, test, GROUP_COLUMN)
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
        "provenance": PROVENANCE_NOTE,
        "phase": "Fase 2: datos listos; entrenamiento en Fase 3",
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
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

PROCESSED_COLUMNS = ["id", "text", "text_normalized", "intent", "command", "source", "group_id"]


def run_pipeline(
    raw_path: Path = EDUCATIONAL_RAW,
    processed_dir: Path = EDUCATIONAL_PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo y devuelve el reporte (dict)."""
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

    processed_dir.mkdir(parents=True, exist_ok=True)
    train[PROCESSED_COLUMNS].to_csv(processed_dir / "train.csv", index=False, encoding="utf-8")
    test[PROCESSED_COLUMNS].to_csv(processed_dir / "test.csv", index=False, encoding="utf-8")

    # Selección de configuración: SOLO train. El OOV de test es descriptivo.
    candidates = evaluate_vectorizer_candidates(train)
    test_oov = describe_test_oov(train, test)
    report = build_report(raw, dedup, removed, validation, train, test, candidates, raw_path, test_oov)
    write_json(reports_dir / "educational_dataset_report.json", report)
    write_markdown(reports_dir / "educational_dataset_report.md", render_markdown(report))
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Preprocesa el dataset del motor educativo (Fase 2).")
    parser.add_argument("--raw", type=Path, default=EDUCATIONAL_RAW)
    parser.add_argument("--processed-dir", type=Path, default=EDUCATIONAL_PROCESSED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    args = parser.parse_args(argv)
    report = run_pipeline(args.raw, args.processed_dir, args.reports_dir)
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
