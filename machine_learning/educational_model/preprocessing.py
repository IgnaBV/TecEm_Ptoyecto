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
métricas de clasificación.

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
        "test_terms_total": total,
        "test_terms_oov": oov,
        "oov_token_pct": round(100 * oov / total, 2) if total else 0.0,
        "oov_type_pct": round(100 * len(oov_types) / len(types), 2) if types else 0.0,
        "test_docs_fully_oov": docs_fully_oov,
    }


def evaluate_vectorizer_candidates(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame | None = None,
    configs: Iterable[str] | None = None,
    text_col: str = TEXT_COLUMN,
) -> list[dict[str, Any]]:
    """Compara configuraciones TF-IDF con estadísticas del vectorizador.

    Ajusta cada candidato SOLO sobre ``train_df[text_col]`` dentro de la función
    (no se guarda nada) y mide: tamaño de vocabulario, densidad/sparsity media
    de la matriz de train y, si se pasa ``test_df``, % de términos de test fuera
    de vocabulario. No es entrenamiento: no hay clasificador ni métricas de
    clasificación.
    """
    names = list(configs) if configs is not None else list(VECTORIZER_CONFIGS)
    train_texts = train_df[text_col].astype(str).tolist()
    results: list[dict[str, Any]] = []
    for name in names:
        vectorizer = build_vectorizer(name)
        matrix = vectorizer.fit_transform(train_texts)
        parts = _vectorizer_parts(vectorizer)
        n_docs, n_features = matrix.shape
        nnz_per_doc = np.diff(matrix.tocsr().indptr)
        density = matrix.nnz / (n_docs * n_features) if n_docs and n_features else 0.0
        row: dict[str, Any] = {
            "config": name,
            "vocabulary_size": int(sum(len(p.vocabulary_) for p in parts)),
            "train_docs": int(n_docs),
            "mean_nonzero_per_doc": round(float(nnz_per_doc.mean()), 2),
            "density_pct": round(100 * density, 4),
            "sparsity_pct": round(100 * (1 - density), 4),
        }
        if test_df is not None:
            row.update(_oov_stats(parts, test_df[text_col].astype(str).tolist()))
        results.append(row)
    return results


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
    "(semilla 42) a partir de una frase base: sin tildes ni signos de apertura, errores "
    "ortográficos moderados y, a veces, cambio de registro (\"porfa\", \"oye\"). "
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
            "note": "Estadísticas del vectorizador ajustado solo sobre train (no se guarda). Sin clasificador ni métricas de clasificación.",
            "results": candidates,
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
    headers = ["Config", "Vocabulario", "No-ceros/doc", "Sparsity %", "OOV test % (ocurrencias)", "OOV test % (tipos)", "Docs test 100 % OOV"]
    rows = [
        [
            c["config"],
            c["vocabulary_size"],
            c["mean_nonzero_per_doc"],
            c["sparsity_pct"],
            c.get("oov_token_pct", "-"),
            c.get("oov_type_pct", "-"),
            c.get("test_docs_fully_oov", "-"),
        ]
        for c in cand
    ]
    lines.append(markdown_table(headers, rows))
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

    candidates = evaluate_vectorizer_candidates(train, test)
    report = build_report(raw, dedup, removed, validation, train, test, candidates, raw_path)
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
        print(f"  {c['config']}: vocab={c['vocabulary_size']} sparsity={c['sparsity_pct']}% oov={c.get('oov_token_pct')}%")
    print(f"Reportes en {args.reports_dir}")


if __name__ == "__main__":
    main()
