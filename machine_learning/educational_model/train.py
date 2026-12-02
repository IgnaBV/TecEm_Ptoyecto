"""Entrenamiento del motor educativo v2 (Fase 3.1).

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.train --version 2.0.0

Escribe SIEMPRE en ``trained_models/versions/educational/<version>/`` y en
``reports/versions/educational/<version>/``; nunca en la raíz de ``trained_models/``
ni de ``reports/`` y nunca promueve (contrato Fase 3.1 §1). La evaluación
independiente (``data/evaluation/``) NO se lee aquí: solo la leen ``evaluate.py`` y
``compare.py``.

Protocolo
---------
1. Selección de modelo SOLO con ``train.csv``: ``StratifiedGroupKFold(5,
   shuffle=True, random_state=42)`` por ``group_id`` (``group_kfold_splits``).
   Cada configuración es un ``Pipeline`` completo (TF-IDF + LogisticRegression),
   re-ajustado dentro de cada pliegue. Rejilla: 8 vectorizadores (palabras,
   ``char_wb`` y uniones ``FeatureUnion``) × 2 normalizaciones (``normalize_text`` v1
   y ``normalize_text_v2`` con marcadores de archivo/ruta) × 6 valores de C × 2
   ``class_weight``. Métrica: media de ``f1_macro``; desempate: menor desviación y
   orden de la rejilla (más simple primero). Baselines ``DummyClassifier``.
2. Refit del mejor en TODO train.
3. Abstención v2: probabilidades fuera de pliegue (OOF) de train + señales léxicas
   v2 + ``ood_calibration_v2.csv`` → umbrales (cobertura, margen, confianza) que
   minimizan las aceptaciones incorrectas con aceptación OOF en dominio mínima; se
   valora además un umbral de confianza por clase con validación cruzada interna.
4. Guardado con ``save_artifact`` y evaluación ÚNICA del artefacto cargado en el
   test v2 (más el conjunto de calibración, descriptivo).
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, make_scorer, precision_score, recall_score
from sklearn.model_selection import cross_val_predict, cross_validate
from sklearn.pipeline import FeatureUnion, Pipeline

from machine_learning.common.artifacts import dataset_fingerprint, save_artifact, utc_now_iso
from machine_learning.common.model_versions import model_paths, report_dir
from machine_learning.common.paths import (
    EDUCATIONAL_ABSTENTION_DIR,
    EDUCATIONAL_PROCESSED_DIR,
    EDUCATIONAL_RAW,
    REPORTS_DIR,
    TRAINED_MODELS_DIR,
)
from machine_learning.common.reporting import _to_builtin, markdown_table, write_json, write_markdown
from machine_learning.educational_model import abstention as ab
from machine_learning.educational_model.abstention import (
    CHAR_GRAM_MIN_LEN,
    MAX_CHARS,
    MAX_SYMBOL_RATIO,
    MESSAGES_V2,
    RULES_V2,
    AbstentionThresholds,
    TextSignals,
    VocabularyView,
    text_signals,
    top2,
)
from machine_learning.educational_model.catalog import CATALOG, check_catalog
from machine_learning.educational_model.evaluate import (
    CRITICAL_PAIRS,
    DEFAULT_CATEGORY_REASONS,
    critical_pair_confusions,
    evaluate_in_domain,
    evaluate_ood_set,
    evaluate_statement_examples,
)
from machine_learning.educational_model.inference import EducationalPredictor
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    NORMALIZERS,
    PROVENANCE_NOTE,
    _single_vectorizer,
    group_kfold_splits,
)

ENGINE = "educational"
SEED = 42
MODEL_NAME = "rootquest_educational_intent_classifier"
DEFAULT_VERSION = "2.0.0"
MAX_ITER = 5000
N_JOBS = 5
TEXT_COLUMN = "text"
TARGET_COLUMN = "intent"
TRAIN_FILE = EDUCATIONAL_PROCESSED_DIR / "train.csv"
TEST_FILE = EDUCATIONAL_PROCESSED_DIR / "test.csv"
CALIBRATION_FILE = EDUCATIONAL_ABSTENTION_DIR / "ood_calibration_v2.csv"
RULES_VERSION = RULES_V2
MESSAGES_VERSION = MESSAGES_V2

# ---------------------------------------------------------------------------
# Espacio de búsqueda: 8 vectorizadores x 2 normalizaciones x 6 C x 2 class_weight = 192
# ---------------------------------------------------------------------------

_WORD = {"analyzer": "word"}
_CHAR = {"analyzer": "char_wb"}
VECTORIZER_GRID: dict[str, dict[str, Any]] = {
    "word_1_1": {"family": "word", "parts": {"word": {**_WORD, "ngram_range": (1, 1)}}},
    "word_1_2": {"family": "word", "parts": {"word": {**_WORD, "ngram_range": (1, 2)}}},
    "char_wb_2_4": {"family": "char_wb", "parts": {"char": {**_CHAR, "ngram_range": (2, 4)}}},
    "char_wb_2_5": {"family": "char_wb", "parts": {"char": {**_CHAR, "ngram_range": (2, 5)}}},
    "char_wb_3_5": {"family": "char_wb", "parts": {"char": {**_CHAR, "ngram_range": (3, 5)}}},
    "union_w1_1_c2_4": {
        "family": "word_char_union",
        "parts": {"word": {**_WORD, "ngram_range": (1, 1)}, "char": {**_CHAR, "ngram_range": (2, 4)}},
    },
    "union_w1_2_c2_5": {
        "family": "word_char_union",
        "parts": {"word": {**_WORD, "ngram_range": (1, 2)}, "char": {**_CHAR, "ngram_range": (2, 5)}},
    },
    "union_w1_2_c3_5": {
        "family": "word_char_union",
        "parts": {"word": {**_WORD, "ngram_range": (1, 2)}, "char": {**_CHAR, "ngram_range": (3, 5)}},
    },
}
NORMALIZER_GRID: tuple[str, ...] = ("v1", "v2_placeholders")
C_GRID: tuple[float, ...] = (1.0, 3.0, 10.0, 30.0, 100.0, 300.0)
CLASS_WEIGHT_GRID: tuple[str | None, ...] = (None, "balanced")

SCORING: dict[str, Any] = {
    "accuracy": "accuracy",
    "balanced_accuracy": "balanced_accuracy",
    "precision_macro": make_scorer(precision_score, average="macro", zero_division=0),
    "recall_macro": make_scorer(recall_score, average="macro", zero_division=0),
    "f1_macro": "f1_macro",
    "precision_weighted": make_scorer(precision_score, average="weighted", zero_division=0),
    "recall_weighted": make_scorer(recall_score, average="weighted", zero_division=0),
    "f1_weighted": "f1_weighted",
}
SELECTION_METRIC = "f1_macro"

# ---------------------------------------------------------------------------
# Abstención: criterio de calibración (solo OOF de train + ood_calibration_v2.csv)
# ---------------------------------------------------------------------------
# Coste a minimizar = (aceptadas incorrectas en dominio / n dominio, OOF)
#                   + (aceptadas OOD / n OOD de calibración)
# sujeto a: aceptación OOF en dominio >= MIN_IN_DOMAIN_ACCEPTANCE.
# El contrato pide >= 0,70; se exige 0,80 en OOF como margen de seguridad porque
# frases nuevas (de otro autor o de estudiantes) suelen recibir menos confianza
# que las OOF de train, así que la aceptación real tiende a ser menor.
MIN_IN_DOMAIN_ACCEPTANCE = 0.80
ALTERNATIVE_MIN_ACCEPTANCE = (0.70, 0.75, 0.80, 0.85, 0.90)
COVERAGE_GRID = tuple(round(float(x), 2) for x in np.arange(0.0, 0.91, 0.1))
MARGIN_GRID = (0.0, 0.02, 0.05, 0.075, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.6)
CONFIDENCE_GRID = tuple(round(float(x), 3) for x in np.arange(0.0, 0.801, 0.025))
# Umbral por clase: la menor confianza (>= la global) cuya precisión OOF de las
# aceptadas de esa clase sea >= PER_CLASS_PRECISION_TARGET. Solo se adopta si en
# validación cruzada interna (elegir en unos pliegues OOF, medir en los otros)
# reduce el coste sin violar la aceptación mínima.
PER_CLASS_PRECISION_TARGET = 0.95
PER_CLASS_MIN_SUPPORT = 10


# ---------------------------------------------------------------------------
# Construcción de pipelines
# ---------------------------------------------------------------------------


def make_vectorizer(name: str, normalizer: str = "v1") -> Any:
    norm = NORMALIZERS[normalizer]
    parts = VECTORIZER_GRID[name]["parts"]
    built = [(part, _single_vectorizer(dict(spec), norm)) for part, spec in parts.items()]
    return built[0][1] if len(built) == 1 else FeatureUnion(built)


def make_pipeline(vectorizer: str, C: float, normalizer: str = "v1", class_weight: str | None = None) -> Pipeline:
    return Pipeline(
        [
            ("tfidf", make_vectorizer(vectorizer, normalizer)),
            ("clf", LogisticRegression(C=C, max_iter=MAX_ITER, random_state=SEED, class_weight=class_weight)),
        ]
    )


def pipeline_from_config(cfg: dict[str, Any]) -> Pipeline:
    return make_pipeline(cfg["vectorizer"], cfg["C"], cfg["normalizer"], cfg["class_weight"])


def make_dummy(strategy: str) -> Pipeline:
    return Pipeline(
        [("tfidf", make_vectorizer("word_1_1")), ("clf", DummyClassifier(strategy=strategy, random_state=SEED))]
    )


def config_grid(
    vectorizers: Iterable[str] | None = None,
    c_values: Iterable[float] | None = None,
    normalizers: Iterable[str] | None = None,
    class_weights: Iterable[str | None] | None = None,
) -> list[dict[str, Any]]:
    vecs = list(vectorizers) if vectorizers is not None else list(VECTORIZER_GRID)
    cs = list(c_values) if c_values is not None else list(C_GRID)
    norms = list(normalizers) if normalizers is not None else list(NORMALIZER_GRID)
    cws = list(class_weights) if class_weights is not None else list(CLASS_WEIGHT_GRID)
    return [
        {
            "config_id": f"{v}__{n}__C{c:g}__cw-{cw or 'none'}",
            "vectorizer": v,
            "family": VECTORIZER_GRID[v]["family"],
            "normalizer": n,
            "C": float(c),
            "class_weight": cw,
        }
        for v in vecs
        for n in norms
        for cw in cws
        for c in cs
    ]


# ---------------------------------------------------------------------------
# Validación cruzada
# ---------------------------------------------------------------------------


def _summarize_cv(scores: dict[str, np.ndarray]) -> dict[str, Any]:
    per_fold = {m: [float(x) for x in scores[f"test_{m}"]] for m in SCORING}
    return {
        "mean": {m: float(np.mean(v)) for m, v in per_fold.items()},
        "std": {m: float(np.std(v)) for m, v in per_fold.items()},
        "per_fold": per_fold,
    }


def _xy(train_df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    return train_df[TEXT_COLUMN].astype(str).to_numpy(), train_df[TARGET_COLUMN].astype(str).to_numpy()


def cross_validate_configs(
    train_df: pd.DataFrame, configs: list[dict[str, Any]], folds: list[tuple[np.ndarray, np.ndarray]]
) -> list[dict[str, Any]]:
    X, y = _xy(train_df)
    results = []
    for order, cfg in enumerate(configs):
        t0 = time.perf_counter()
        scores = cross_validate(pipeline_from_config(cfg), X, y, cv=folds, scoring=SCORING, n_jobs=N_JOBS, error_score="raise")
        results.append({**cfg, "grid_order": order, **_summarize_cv(scores), "cv_seconds": time.perf_counter() - t0})
    return results


def _rank_key(r: dict[str, Any]) -> tuple[float, float, int]:
    return (-round(r["mean"][SELECTION_METRIC], 10), round(r["std"][SELECTION_METRIC], 10), r["grid_order"])


def select_best(results: list[dict[str, Any]]) -> dict[str, Any]:
    return min(results, key=_rank_key)


def cross_validate_dummies(train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]]) -> dict[str, Any]:
    X, y = _xy(train_df)
    return {
        f"dummy_{s}": _summarize_cv(cross_validate(make_dummy(s), X, y, cv=folds, scoring=SCORING))
        for s in ("most_frequent", "stratified")
    }


def fold_group_check(train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, int]]:
    g = train_df["group_id"].to_numpy()
    return [
        {"fold": k, "n_fit": int(len(fit)), "n_val": int(len(val)), "shared_groups": len(set(g[fit]) & set(g[val]))}
        for k, (fit, val) in enumerate(folds)
    ]


def best_per_family(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = {}
    for r in sorted(results, key=_rank_key):
        key = (r["family"], r["normalizer"])
        out.setdefault(key, r)
    return [
        {"family": f, "normalizer": n, "config_id": r["config_id"], "f1_macro_mean": r["mean"]["f1_macro"],
         "f1_macro_std": r["std"]["f1_macro"], "accuracy_mean": r["mean"]["accuracy"]}
        for (f, n), r in sorted(out.items(), key=lambda kv: _rank_key(kv[1]))
    ]


# ---------------------------------------------------------------------------
# Abstención: señales y selección de umbrales
# ---------------------------------------------------------------------------


def _signal_rows(signals: list[TextSignals], proba: np.ndarray, classes: list[str]) -> pd.DataFrame:
    rows = []
    for i, s in enumerate(signals):
        valid = s.pre_reason is None
        p1, p2 = top2(proba[i]) if valid else (0.0, 0.0)
        rows.append(
            {
                "pre": not valid,
                "negation": s.negation,
                "multi": s.multi_action,
                "unsupported": s.unsupported,
                "coverage": s.coverage,
                "p1": p1,
                "margin": p1 - p2,
                "top": classes[int(np.argmax(proba[i]))] if valid else None,
            }
        )
    return pd.DataFrame(rows)


def out_of_fold_signals(
    cfg: dict[str, Any], train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]], classes: list[str]
) -> tuple[pd.DataFrame, np.ndarray]:
    """Probabilidades OOF + señales v2 con el vocabulario de cada pliegue."""
    X, y = _xy(train_df)
    proba = cross_val_predict(pipeline_from_config(cfg), X, y, cv=folds, method="predict_proba", n_jobs=N_JOBS)
    signals: list[TextSignals | None] = [None] * len(X)
    fold_of = np.empty(len(X), dtype=int)
    for k, (fit_idx, val_idx) in enumerate(folds):
        fold_model = clone(pipeline_from_config(cfg)).fit(X[fit_idx], y[fit_idx])
        if list(fold_model.classes_) != classes:
            raise ValueError("Pliegue sin todas las clases")
        vocab = VocabularyView.from_pipeline(fold_model)
        for i in val_idx:
            signals[i] = text_signals(X[i], vocab, RULES_VERSION)
            fold_of[i] = k
    df = _signal_rows(signals, proba, classes)  # type: ignore[arg-type]
    df["true"] = y
    df["pred"] = np.array(classes)[proba.argmax(axis=1)]
    df["correct"] = df["pred"] == df["true"]
    df["fold"] = fold_of
    return df, proba


def ood_signals(pipeline: Pipeline, ood_df: pd.DataFrame, classes: list[str]) -> pd.DataFrame:
    vocab = VocabularyView.from_pipeline(pipeline)
    texts = ood_df["text"].astype(str).tolist()
    signals = [text_signals(t, vocab, RULES_VERSION) for t in texts]
    valid = [i for i, s in enumerate(signals) if s.pre_reason is None]
    proba = np.zeros((len(texts), len(classes)))
    if valid:
        proba[valid] = pipeline.predict_proba([texts[i] for i in valid])
    df = _signal_rows(signals, proba, classes)
    df["category"] = ood_df["category"].to_numpy()
    return df


def abstain_mask(
    sig: pd.DataFrame, cov: float, margin: float, conf: float, per_class: dict[str, float] | None = None
) -> np.ndarray:
    conf_arr = np.full(len(sig), conf, dtype=float)
    if per_class:
        conf_arr = np.array([per_class.get(t, conf) if t is not None else conf for t in sig["top"]], dtype=float)
    return (
        sig["pre"].to_numpy()
        | sig["negation"].to_numpy()
        | sig["unsupported"].to_numpy()
        | (sig["coverage"].to_numpy() < cov)
        | sig["multi"].to_numpy()
        | (sig["margin"].to_numpy() < margin)
        | (sig["p1"].to_numpy() < conf_arr)
    )


def operating_point(
    ind: pd.DataFrame, ood: pd.DataFrame, cov: float, margin: float, conf: float, per_class: dict[str, float] | None = None
) -> dict[str, Any]:
    acc_in = ~abstain_mask(ind, cov, margin, conf, per_class)
    acc_ood = ~abstain_mask(ood, cov, margin, conf, per_class)
    correct = ind["correct"].to_numpy()
    wrong_rate = float((acc_in & ~correct).mean())
    ood_acc = float(acc_ood.mean()) if len(ood) else 0.0
    return {
        "min_coverage": cov,
        "min_margin": margin,
        "min_confidence": conf,
        "in_domain_acceptance": float(acc_in.mean()),
        "in_domain_correct_acceptance": float((acc_in & correct).mean()),
        "in_domain_wrong_acceptance": wrong_rate,
        "in_domain_accuracy_among_accepted": float(correct[acc_in].mean()) if acc_in.any() else None,
        "ood_acceptance": ood_acc,
        "ood_rejection": 1.0 - ood_acc,
        "cost": wrong_rate + ood_acc,
    }


def _choose(points: list[dict[str, Any]], min_acceptance: float) -> tuple[dict[str, Any], bool]:
    feasible = [p for p in points if p["in_domain_acceptance"] >= min_acceptance - 1e-12]
    key = lambda p: (round(p["cost"], 10), -p["in_domain_acceptance"], p["min_confidence"], p["min_margin"], p["min_coverage"])  # noqa: E731
    if feasible:
        return min(feasible, key=key), True
    return max(points, key=lambda p: (p["in_domain_acceptance"], -p["cost"])), False


def grid_points(ind: pd.DataFrame, ood: pd.DataFrame) -> list[dict[str, Any]]:
    return [operating_point(ind, ood, c, m, t) for c in COVERAGE_GRID for m in MARGIN_GRID for t in CONFIDENCE_GRID]


def per_class_confidence(ind: pd.DataFrame, cov: float, margin: float, conf: float, classes: list[str]) -> dict[str, float]:
    """Por clase: menor confianza >= ``conf`` con precisión OOF de aceptadas >= objetivo."""
    base = ~abstain_mask(ind, cov, margin, 0.0)
    out = {}
    for c in classes:
        sel = base & (ind["top"].to_numpy() == c)
        chosen = conf
        for t in [x for x in CONFIDENCE_GRID if x >= conf] + [1.0]:
            m = sel & (ind["p1"].to_numpy() >= t)
            if m.sum() < PER_CLASS_MIN_SUPPORT:
                chosen = t
                break
            if ind["correct"].to_numpy()[m].mean() >= PER_CLASS_PRECISION_TARGET:
                chosen = t
                break
        out[c] = float(chosen)
    return out


def per_class_cross_check(ind: pd.DataFrame, ood: pd.DataFrame, classes: list[str], min_acceptance: float) -> dict[str, Any]:
    """Validación cruzada interna del umbral por clase frente al global (pliegues OOF pares/impares)."""
    halves = [ind["fold"].to_numpy() % 2 == 0, ind["fold"].to_numpy() % 2 == 1]
    res = []
    for k in (0, 1):
        fit, held = ind[halves[k]].reset_index(drop=True), ind[halves[1 - k]].reset_index(drop=True)
        g, _ = _choose(grid_points(fit, ood), min_acceptance)
        pc = per_class_confidence(fit, g["min_coverage"], g["min_margin"], g["min_confidence"], classes)
        glob = operating_point(held, ood, g["min_coverage"], g["min_margin"], g["min_confidence"])
        pcls = operating_point(held, ood, g["min_coverage"], g["min_margin"], g["min_confidence"], pc)
        res.append({"fit_half": k, "global_on_held": glob, "per_class_on_held": pcls})
    mean = lambda key, which: float(np.mean([r[which][key] for r in res]))  # noqa: E731
    adopt = (
        mean("cost", "per_class_on_held") < mean("cost", "global_on_held") - 1e-9
        and min(r["per_class_on_held"]["in_domain_acceptance"] for r in res) >= min_acceptance
    )
    return {
        "halves": res,
        "mean_cost_global": mean("cost", "global_on_held"),
        "mean_cost_per_class": mean("cost", "per_class_on_held"),
        "mean_acceptance_global": mean("in_domain_acceptance", "global_on_held"),
        "mean_acceptance_per_class": mean("in_domain_acceptance", "per_class_on_held"),
        "adopted": bool(adopt),
    }


def select_thresholds(
    ind: pd.DataFrame, ood: pd.DataFrame, classes: list[str] | None = None, min_acceptance: float = MIN_IN_DOMAIN_ACCEPTANCE
) -> dict[str, Any]:
    """Elige (cobertura, margen, confianza) y, si mejora en CV interna, confianzas por clase."""
    points = grid_points(ind, ood)
    best, met = _choose(points, min_acceptance)
    alternatives = {f"{a:.2f}": {**_choose(points, a)[0], "constraint_met": _choose(points, a)[1]} for a in ALTERNATIVE_MIN_ACCEPTANCE}
    c0, m0, t0 = best["min_coverage"], best["min_margin"], best["min_confidence"]
    curves = {
        "min_confidence": [operating_point(ind, ood, c0, m0, t) for t in CONFIDENCE_GRID],
        "min_margin": [operating_point(ind, ood, c0, m, t0) for m in MARGIN_GRID],
        "min_coverage": [operating_point(ind, ood, c, m0, t0) for c in COVERAGE_GRID],
    }
    out: dict[str, Any] = {
        "selected": best,
        "min_in_domain_acceptance": min_acceptance,
        "constraint_met": met,
        "n_grid_points": len(points),
        "alternative_min_acceptance": alternatives,
        "rules_only_reference": operating_point(ind, ood, 0.0, 0.0, 0.0),
        "curves": curves,
        "per_class": None,
    }
    if classes is not None and "fold" in ind:
        check = per_class_cross_check(ind, ood, classes, min_acceptance)
        pc = per_class_confidence(ind, c0, m0, t0, classes)
        out["per_class"] = {
            "cross_check": check,
            "candidate_thresholds": pc,
            "operating_point_full_oof": operating_point(ind, ood, c0, m0, t0, pc),
            "adopted": check["adopted"],
        }
    return out


def lexical_rule_report(ind: pd.DataFrame, ood: pd.DataFrame) -> dict[str, Any]:
    """Cuántas frases dispara cada regla léxica (OOF train = falsas abstenciones; calibración OOD = aciertos)."""
    out: dict[str, Any] = {}
    for rule in ("negation", "multi", "unsupported"):
        out[rule] = {
            "train_in_domain_triggered": int(ind[rule].sum()),
            "train_in_domain_rate": float(ind[rule].mean()),
            "calibration_ood_triggered": int(ood[rule].sum()),
            "calibration_ood_by_category": {str(c): int(g[rule].sum()) for c, g in ood.groupby("category")},
        }
    return out


def oof_confusion(ind: pd.DataFrame, classes: list[str], cov: float, margin: float, conf: float, per_class: dict[str, float] | None) -> dict[str, Any]:
    accepted = ~abstain_mask(ind, cov, margin, conf, per_class)
    cm = confusion_matrix(ind["true"], ind["pred"], labels=classes)
    return {
        "labels": classes,
        "matrix": cm.tolist(),
        "critical_pairs_classifier": critical_pair_confusions(ind["true"], ind["pred"]),
        "critical_pairs_accepted": critical_pair_confusions(ind["true"], [p if a else None for p, a in zip(ind["pred"], accepted)]),
    }


# ---------------------------------------------------------------------------
# Entrenamiento completo
# ---------------------------------------------------------------------------

LIMITATIONS = [
    "Dataset v2 (1.200 frases, 666 bases) redactado por el desarrollador con ayuda de IA para el proyecto: NO son instrucciones de estudiantes reales; el rendimiento con texto real puede ser menor.",
    "La evaluación independiente la redactó el mismo tipo de autor (IA, a ciegas del dataset): puede compartir su sesgo de estilo y sus métricas pueden ser optimistas.",
    "El test v1 (48 frases) se inspeccionó parcialmente en la Fase 2: es solo un conjunto de regresión histórico.",
    "El modelo solo identifica el comando base: no extrae parámetros (nombres de archivo, rutas, opciones).",
    "La probabilidad de LogisticRegression no garantiza que la entrada pertenezca al dominio: siempre reparte probabilidad entre las 10 clases. La abstención combina reglas léxicas, cobertura de vocabulario y umbrales.",
    "Las reglas de negación, multiacción y tareas no soportadas son léxicas (español) y pueden fallar con formulaciones no previstas.",
    "Los conjuntos OOD (calibración 127 frases) son pequeños y redactados a mano.",
]


def _resolve_outputs(
    version: str, model_path: Path | None, metadata_path: Path | None, report_base: Path | None, save_report: bool
) -> tuple[Path, Path, Path | None]:
    default_model, default_meta = model_paths(ENGINE, version)
    model_path = Path(model_path) if model_path is not None else default_model
    metadata_path = Path(metadata_path) if metadata_path is not None else default_meta
    if report_base is None and save_report:
        report_base = report_dir(ENGINE, version) / "educational_training_report"
    for p in (model_path, metadata_path):
        if p.resolve().parent == TRAINED_MODELS_DIR.resolve():
            raise ValueError("El entrenamiento nunca escribe en la raíz de trained_models/ (usa promote)")
    if report_base is not None and Path(report_base).resolve().parent == REPORTS_DIR.resolve():
        raise ValueError("El entrenamiento nunca escribe en la raíz de reports/")
    return model_path, metadata_path, report_base


def run_training(
    version: str = DEFAULT_VERSION,
    train_path: Path = TRAIN_FILE,
    test_path: Path = TEST_FILE,
    raw_path: Path = EDUCATIONAL_RAW,
    calibration_path: Path = CALIBRATION_FILE,
    model_path: Path | None = None,
    metadata_path: Path | None = None,
    report_base: Path | None = None,
    save_report: bool = True,
    vectorizers: Iterable[str] | None = None,
    c_values: Iterable[float] | None = None,
    normalizers: Iterable[str] | None = None,
    class_weights: Iterable[str | None] | None = None,
) -> dict[str, Any]:
    """Ejecuta el protocolo completo. Devuelve ``{"pipeline", "metadata", "report", "cv_results", "folds", ...}``."""
    model_path, metadata_path, report_base = _resolve_outputs(version, model_path, metadata_path, report_base, save_report)
    t0 = time.perf_counter()
    train_df = pd.read_csv(train_path, encoding="utf-8")
    test_df = pd.read_csv(test_path, encoding="utf-8")
    calib_df = pd.read_csv(calibration_path, encoding="utf-8", keep_default_na=False)
    classes = sorted(INTENT_TO_COMMAND)
    check_catalog(classes)
    if sorted(train_df[TARGET_COLUMN].unique()) != classes:
        raise ValueError("train.csv no contiene exactamente las 10 intents")

    # 1. CV por grupos SOLO en train
    folds = group_kfold_splits(train_df, n_splits=5, seed=SEED)
    configs = config_grid(vectorizers, c_values, normalizers, class_weights)
    cv_results = cross_validate_configs(train_df, configs, folds)
    best_cfg = select_best(cv_results)
    dummies_cv = cross_validate_dummies(train_df, folds)
    t_cv = time.perf_counter() - t0

    # 2. Refit en todo train
    X_train, y_train = _xy(train_df)
    pipeline = pipeline_from_config(best_cfg).fit(X_train, y_train)
    if list(pipeline.classes_) != classes:
        raise ValueError("Clases del modelo distintas de las esperadas")

    # 3. Abstención: OOF de train + calibración OOD v2 (nunca test ni evaluación)
    ind_sig, _ = out_of_fold_signals(best_cfg, train_df, folds, classes)
    ood_sig = ood_signals(pipeline, calib_df, classes)
    selection = select_thresholds(ind_sig, ood_sig, classes)
    sel = selection["selected"]
    thresholds = AbstentionThresholds(sel["min_coverage"], sel["min_margin"], sel["min_confidence"])
    per_class = selection["per_class"]["candidate_thresholds"] if (selection["per_class"] or {}).get("adopted") else None
    final_point = operating_point(ind_sig, ood_sig, *thresholds.to_dict().values(), per_class)
    oof_conf = oof_confusion(ind_sig, classes, sel["min_coverage"], sel["min_margin"], sel["min_confidence"], per_class)
    rules_report = lexical_rule_report(ind_sig, ood_sig)
    t_fit = time.perf_counter() - t0

    hyper = {
        "vectorizer": best_cfg["vectorizer"],
        "vectorizer_family": best_cfg["family"],
        "vectorizer_parts": VECTORIZER_GRID[best_cfg["vectorizer"]]["parts"],
        "normalizer": best_cfg["normalizer"],
        "tfidf_common": {
            "preprocessor": (
                "preprocessing.normalize_text (fold_accents=True, keep_enye=True)"
                if best_cfg["normalizer"] == "v1"
                else "preprocessing.normalize_text_v2 (normalize_text + nombres de archivo -> __f__, rutas -> __r__)"
            ),
            "lowercase": False,
            "stop_words": None,
            "sublinear_tf": False,
            "min_df": 1,
            "word_token_pattern": r"(?u)[^\s]+",
        },
        "C": best_cfg["C"],
        "class_weight": best_cfg["class_weight"],
        "solver": "lbfgs",
        "max_iter": MAX_ITER,
        "random_state": SEED,
    }
    abstention_meta: dict[str, Any] = {
        "thresholds": thresholds.to_dict(),
        "rules_version": RULES_VERSION,
        "messages_version": MESSAGES_VERSION,
        "min_confidence_by_class": per_class,
        "rules_order": [
            "empty_input: texto vacío o solo espacios",
            f"invalid_input: > {MAX_CHARS} caracteres, sin letras, > {int(MAX_SYMBOL_RATIO * 100)} % de símbolos o ningún fragmento alfabético con aspecto de palabra",
            "out_of_scope: negación explícita (reglas v2), tarea de terminal no soportada (lexicón v2) o cobertura de vocabulario < min_coverage",
            "ambiguous: >= 2 acciones distintas coordinadas (v2: más verbos, coordinadores y comas) o margen top1-top2 < min_margin",
            "low_confidence: probabilidad máxima < min_confidence (o el umbral de su clase si min_confidence_by_class no es nulo)",
        ],
        "lexical_rules_v2": {
            "negations": sorted(ab.NEGATIONS_V2),
            "negated_pairs": sorted(" ".join(p) for p in ab.NEGATED_PAIRS_V2),
            "knowledge_verb_exceptions": sorted(ab.KNOWLEDGE_VERBS_V2),
            "coordinators": sorted(ab.COORDINATORS_V2) + [", ;"],
            "unsupported_prefixes": list(ab.UNSUPPORTED_PREFIXES_V2),
            "unsupported_words": sorted(ab.UNSUPPORTED_WORDS_V2),
            "note": "Listas generales de formas verbales y de tareas de terminal; no contienen frases concretas de ningún conjunto.",
        },
        "coverage_definition": (
            "Media, sobre las palabras de contenido (solo letras, fuera de STOPWORDS; rutas y nombres de archivo excluidos), "
            f"de: 1 si la palabra está en el vocabulario de palabras del TF-IDF; si no, fracción de sus n-gramas char_wb de longitud >= {CHAR_GRAM_MIN_LEN} "
            "presentes en el vocabulario (si el vectorizador tiene parte de caracteres). Sin palabras de contenido = 0."
        ),
        "criterion": (
            f"Rejilla de {selection['n_grid_points']} combinaciones (cobertura x margen x confianza). Datos: probabilidades "
            "fuera de pliegue de train (cross_val_predict, mismos 5 pliegues por grupos; la cobertura usa el vocabulario de cada "
            "pliegue) + ood_calibration_v2.csv. Se minimiza coste = aceptadas incorrectas en dominio / n + aceptadas OOD / n OOD, "
            f"sujeto a aceptación OOF en dominio >= {MIN_IN_DOMAIN_ACCEPTANCE} (objetivo del contrato >= 0,70; margen de seguridad). "
            "Desempate: mayor aceptación y umbrales más bajos. Umbral por clase: solo si en validación cruzada interna (pliegues "
            "pares/impares) reduce el coste. Ni test ni la evaluación independiente se usan."
        ),
        "calibration_operating_point": final_point,
        "per_class_evaluation": selection["per_class"],
        "warning": "La probabilidad de LogisticRegression no garantiza que la entrada esté en el dominio.",
    }
    metadata = {
        "name": MODEL_NAME,
        "version": version,
        "algorithm": f"TF-IDF ({best_cfg['family']}) + Logistic Regression",
        "algorithm_id": "tfidf_logistic_regression",
        "hyperparameters": hyper,
        "features": [TEXT_COLUMN],
        "target": TARGET_COLUMN,
        "classes": classes,
        "commands": {c: CATALOG[c]["command"] for c in classes},
        "trained_at": utc_now_iso(),
        "seed": SEED,
        "datasets": dataset_fingerprint(raw_path, train_path, test_path),
        "abstention_datasets": dataset_fingerprint(calibration_path),
        "metrics": {
            "selection_metric": SELECTION_METRIC,
            "cv": {"mean": best_cfg["mean"], "std": best_cfg["std"]},
            "cv_baselines": {k: {"mean": v["mean"], "std": v["std"]} for k, v in dummies_cv.items()},
        },
        "abstention": abstention_meta,
        "data_provenance": (
            PROVENANCE_NOTE
            + " Dataset v2 (Fase 3.1): 1.200 frases redactadas por el desarrollador asistido por IA (authored_base / "
            "authored_variant); NO son instrucciones de estudiantes reales. Calibración de abstención: "
            "ood_calibration_v2.csv (127 frases redactadas, authored_ood_v2)."
        ),
        "limitations": LIMITATIONS,
    }

    # 4. Guardado y evaluación ÚNICA del artefacto cargado en test v2
    saved_meta = save_artifact(pipeline, model_path, metadata, metadata_path)
    predictor = EducationalPredictor.from_files(model_path, metadata_path)
    test_eval = evaluate_in_domain(predictor, test_df, train_df)
    calib_eval = evaluate_ood_set(predictor, calib_df, DEFAULT_CATEGORY_REASONS)
    test_metrics = test_eval["classifier"]["metrics"]
    saved_meta["metrics"]["test"] = test_metrics
    saved_meta["metrics"]["test_with_abstention"] = {
        k: test_eval["with_abstention"][k]
        for k in ("acceptance_rate", "abstention_rate", "accepted_accuracy", "wrong_acceptance_rate", "f1_macro_after_abstention")
    }
    saved_meta.pop("artifact")
    saved_meta = save_artifact(pipeline, model_path, saved_meta, metadata_path)
    elapsed = time.perf_counter() - t0

    report = build_report(
        best_cfg, cv_results, dummies_cv, folds, train_df, hyper, saved_meta, selection, final_point, oof_conf,
        rules_report, test_eval, calib_eval, evaluate_statement_examples(predictor),
        timing={"cv_seconds": t_cv, "train_and_calibration_seconds": t_fit, "total_seconds": elapsed},
    )
    if report_base is not None:
        write_report(report, Path(report_base))
    return {
        "pipeline": pipeline,
        "metadata": saved_meta,
        "report": report,
        "cv_results": cv_results,
        "folds": folds,
        "model_path": model_path,
        "metadata_path": metadata_path,
    }


# ---------------------------------------------------------------------------
# Reporte
# ---------------------------------------------------------------------------


def build_report(
    best_cfg: dict[str, Any],
    cv_results: list[dict[str, Any]],
    dummies_cv: dict[str, Any],
    folds: list[tuple[np.ndarray, np.ndarray]],
    train_df: pd.DataFrame,
    hyper: dict[str, Any],
    meta: dict[str, Any],
    selection: dict[str, Any],
    final_point: dict[str, Any],
    oof_conf: dict[str, Any],
    rules_report: dict[str, Any],
    test_eval: dict[str, Any],
    calib_eval: dict[str, Any],
    statement_examples: list[dict[str, Any]],
    timing: dict[str, float],
) -> dict[str, Any]:
    ranking = sorted(cv_results, key=_rank_key)
    test = test_eval["classifier"]["metrics"]
    tw = test_eval["with_abstention"]
    summary = {
        "model": meta["name"],
        "version": meta["version"],
        "algorithm": meta["algorithm"],
        "selected_config": best_cfg["config_id"],
        "hyperparameters": {k: hyper[k] for k in ("vectorizer", "normalizer", "C", "class_weight")},
        "selection_metric": SELECTION_METRIC,
        "cv_f1_macro_mean": best_cfg["mean"]["f1_macro"],
        "cv_f1_macro_std": best_cfg["std"]["f1_macro"],
        "cv_accuracy_mean": best_cfg["mean"]["accuracy"],
        "cv_accuracy_std": best_cfg["std"]["accuracy"],
        "test_metrics": test,
        "test_with_abstention": {k: tw[k] for k in ("n", "acceptance_rate", "abstention_rate", "accepted_accuracy", "wrong_acceptance_rate", "f1_macro_after_abstention")},
        "baselines": {
            "cv": {k: {"f1_macro_mean": v["mean"]["f1_macro"], "f1_macro_std": v["std"]["f1_macro"], "accuracy_mean": v["mean"]["accuracy"]} for k, v in dummies_cv.items()},
            "test": {k: {"accuracy": v["accuracy"], "f1_macro": v["f1_macro"]} for k, v in test_eval["dummy_baselines"].items()},
        },
        "abstention_thresholds": meta["abstention"]["thresholds"],
        "abstention_min_confidence_by_class": meta["abstention"]["min_confidence_by_class"],
        "abstention_rules_version": meta["abstention"]["rules_version"],
        "calibration_operating_point": final_point,
        "calibration_ood_abstention_rate": calib_eval["abstention_rate"],
        "n_configurations": len(cv_results),
        "training_time_seconds": round(timing["train_and_calibration_seconds"], 3),
    }
    return _to_builtin(
        {
            "summary": summary,
            "protocol": {
                "cv": "StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42) sobre train, agrupado por group_id",
                "pipeline_in_cv": "Pipeline completo (TF-IDF + LogisticRegression) re-ajustado en cada pliegue",
                "selection": "media de f1_macro; desempate: menor std y orden de la rejilla",
                "refit": "mejor configuración re-ajustada en todo train.csv",
                "test_usage": "una única evaluación final del artefacto cargado; no se usa para elegir hiperparámetros ni umbrales",
                "frozen_evaluation_set": "no se lee en el entrenamiento (solo evaluate.py / compare.py)",
                "fold_group_check": fold_group_check(train_df, folds),
                "class_counts_train": {str(k): int(v) for k, v in train_df[TARGET_COLUMN].value_counts().sort_index().items()},
                "n_train": int(len(train_df)),
            },
            "search_space": {
                "vectorizers": {k: v for k, v in VECTORIZER_GRID.items() if k in {r["vectorizer"] for r in cv_results}},
                "normalizers": sorted({r["normalizer"] for r in cv_results}),
                "C": sorted({r["C"] for r in cv_results}),
                "class_weight": sorted({str(r["class_weight"]) for r in cv_results}),
                "n_configurations": len(cv_results),
            },
            "best_per_family": best_per_family(cv_results),
            "cv_results": [
                {"rank": i + 1, **{k: r[k] for k in ("config_id", "vectorizer", "family", "normalizer", "C", "class_weight", "mean", "std")}}
                for i, r in enumerate(ranking)
            ],
            "best_model_per_fold": best_cfg["per_fold"],
            "cv_baselines": dummies_cv,
            "oof_confusion": oof_conf,
            "test_evaluation": test_eval,
            "abstention": {
                "thresholds": meta["abstention"]["thresholds"],
                "min_confidence_by_class": meta["abstention"]["min_confidence_by_class"],
                "criterion": meta["abstention"]["criterion"],
                "rules_order": meta["abstention"]["rules_order"],
                "coverage_definition": meta["abstention"]["coverage_definition"],
                "warning": meta["abstention"]["warning"],
                "lexical_rules": rules_report,
                "calibration": {"data": "OOF de train + ood_calibration_v2.csv", **selection, "final_operating_point": final_point},
                "calibration_set_with_final_model": calib_eval,
                "statement_examples": statement_examples,
            },
            "timing_seconds": timing,
            "metadata_ref": {"artifact": meta["artifact"], "trained_at": meta["trained_at"], "datasets": meta["datasets"]},
            "limitations": meta["limitations"],
        }
    )


def _f(x: Any) -> str:
    return "—" if x is None else f"{x:.4f}"


def _pairs(pairs: list[dict[str, Any]]) -> str:
    return "; ".join(f"{p['pair']}: {p['a_to_b']} / {p['b_to_a']}" for p in pairs)


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    tm = s["test_metrics"]
    tw = s["test_with_abstention"]
    ab_ = report["abstention"]
    cal = ab_["calibration"]
    fp = cal["final_operating_point"]
    lines = [
        f"# Reporte de entrenamiento: motor educativo v{s['version']}",
        "",
        f"Modelo `{s['model']}` v{s['version']}: {s['algorithm']}. Configuración elegida: `{s['selected_config']}`.",
        f"Generado: {report['metadata_ref']['trained_at']}. Solo datos medidos. Train: {report['protocol']['n_train']} frases.",
        "",
        "> Dataset redactado por el desarrollador con ayuda de IA; **no son instrucciones de estudiantes reales**.",
        "",
        "## Resumen",
        "",
        f"- F1 macro en CV (5 pliegues por grupos, solo train): **{s['cv_f1_macro_mean']:.4f} ± {s['cv_f1_macro_std']:.4f}**; "
        f"accuracy {s['cv_accuracy_mean']:.4f} ± {s['cv_accuracy_std']:.4f} ({s['n_configurations']} configuraciones)",
        "- Baselines CV: " + ", ".join(f"{k} F1 macro {v['f1_macro_mean']:.4f} ± {v['f1_macro_std']:.4f}" for k, v in s["baselines"]["cv"].items()),
        f"- Test v2 (n={tm['n']}), clasificador: accuracy {tm['accuracy']:.4f}, F1 macro {tm['f1_macro']:.4f}, balanced accuracy {tm['balanced_accuracy']:.4f}",
        f"- Test v2, tutor (con abstención): aceptación {_f(tw['acceptance_rate'])}, accuracy de aceptadas {_f(tw['accepted_accuracy'])}, "
        f"aceptadas incorrectas / total {_f(tw['wrong_acceptance_rate'])}, F1 macro tras abstención {_f(tw['f1_macro_after_abstention'])}",
        f"- Umbrales: {s['abstention_thresholds']}; por clase: {s['abstention_min_confidence_by_class'] or 'no (ver CV interna)'}; reglas {s['abstention_rules_version']}",
        f"- Tiempo (CV + refit + calibración): {s['training_time_seconds']} s",
        "",
        "## Mejor configuración por familia y normalización (CV)",
        "",
        markdown_table(["Familia", "Normalización", "Config", "F1 macro", "Accuracy"],
                       [[r["family"], r["normalizer"], r["config_id"], f"{r['f1_macro_mean']:.4f} ± {r['f1_macro_std']:.4f}", f"{r['accuracy_mean']:.4f}"]
                        for r in report["best_per_family"]]),
        "",
        "## Top 20 configuraciones (CV, media ± desviación)",
        "",
        markdown_table(
            ["#", "Config", "F1 macro", "Accuracy", "Bal. acc."],
            [[r["rank"], r["config_id"], f"{r['mean']['f1_macro']:.4f} ± {r['std']['f1_macro']:.4f}",
              f"{r['mean']['accuracy']:.4f} ± {r['std']['accuracy']:.4f}", f"{r['mean']['balanced_accuracy']:.4f} ± {r['std']['balanced_accuracy']:.4f}"]
             for r in report["cv_results"][:20]],
        ),
        "",
        "La lista completa está en el JSON (`cv_results`).",
        "",
        "### Mejor modelo por pliegue",
        "",
        markdown_table(
            ["Métrica", *[f"Pliegue {i}" for i in range(len(report["best_model_per_fold"]["f1_macro"]))]],
            [[m, *[f"{x:.4f}" for x in v]] for m, v in report["best_model_per_fold"].items()],
        ),
        "",
        "## Pares críticos (real a→b / b→a)",
        "",
        f"- OOF train, clasificador: {_pairs(report['oof_confusion']['critical_pairs_classifier'])}",
        f"- OOF train, aceptadas: {_pairs(report['oof_confusion']['critical_pairs_accepted'])}",
        f"- Test v2, clasificador: {_pairs(report['test_evaluation']['classifier']['critical_pairs'])}",
        f"- Test v2, aceptadas: {_pairs(report['test_evaluation']['with_abstention']['critical_pairs_accepted'])}",
        "",
        "### Matriz de confusión OOF (filas = real, columnas = predicho)",
        "",
    ]
    cm = report["oof_confusion"]
    lines.append(markdown_table(["real \\ pred", *[c[:10] for c in cm["labels"]]], [[c, *row] for c, row in zip(cm["labels"], cm["matrix"])]))
    te = report["test_evaluation"]
    lines += [
        "",
        "## Test v2 (evaluación única)",
        "",
        markdown_table(["Métrica", "Modelo", *te["dummy_baselines"].keys()],
                       [[m, _f(tm[m]), *[_f(b[m]) for b in te["dummy_baselines"].values()]] for m in tm if m != "n"]),
        "",
        markdown_table(
            ["Intent", "F1 clasif.", "Precision tras abst.", "Recall tras abst.", "F1 tras abst.", "Abstenciones"],
            [[c, _f(te["classifier"]["per_class"][c]["f1-score"]), _f(v["precision"]), _f(v["recall"]), _f(v["f1"]), v["abstained"]]
             for c, v in te["with_abstention"]["per_intent_after_abstention"].items()],
        ),
        "",
        "### Matriz de confusión test v2",
        "",
    ]
    cmt = te["classifier"]["confusion_matrix"]
    lines.append(markdown_table(["real \\ pred", *[c[:10] for c in cmt["labels"]]], [[c, *row] for c, row in zip(cmt["labels"], cmt["matrix"])]))
    lines += ["", "Pares más confundidos (clasificador):"]
    for p in te["classifier"]["most_confused_pairs"]:
        lines.append(f"- `{p['true']}` → `{p['predicted']}` ({p['count']}): " + "; ".join(f"«{e['text']}»" for e in p["examples"]))
    lr = ab_["lexical_rules"]
    lines += [
        "",
        "## Abstención v2",
        "",
        f"> {ab_['warning']}",
        "",
        f"Criterio: {ab_['criterion']}",
        "",
        "Orden de reglas: " + " → ".join(r.split(":")[0] for r in ab_["rules_order"]),
        "",
        f"- Punto elegido (OOF + calibración): aceptación en dominio {fp['in_domain_acceptance']:.4f}, accuracy de aceptadas "
        f"{_f(fp['in_domain_accuracy_among_accepted'])}, aceptadas incorrectas {fp['in_domain_wrong_acceptance']:.4f}, "
        f"aceptación OOD de calibración {fp['ood_acceptance']:.4f}",
        f"- Solo reglas (sin umbrales): aceptación {cal['rules_only_reference']['in_domain_acceptance']:.4f}, accuracy de aceptadas "
        f"{_f(cal['rules_only_reference']['in_domain_accuracy_among_accepted'])}, aceptación OOD {cal['rules_only_reference']['ood_acceptance']:.4f}",
        "",
        "### Reglas léxicas (falsas abstenciones en train vs. aciertos en calibración)",
        "",
        markdown_table(["Regla", "Train (en dominio) disparadas", "Calibración OOD disparadas", "Por categoría"],
                       [[k, f"{v['train_in_domain_triggered']} ({v['train_in_domain_rate']:.4f})", v["calibration_ood_triggered"], v["calibration_ood_by_category"]]
                        for k, v in lr.items()]),
        "",
        "### Restricciones de aceptación probadas",
        "",
        markdown_table(
            ["Aceptación mínima", "Cumplida", "cobertura", "margen", "confianza", "Aceptación OOF", "Acc. aceptadas OOF", "Incorrectas OOF", "Aceptación OOD"],
            [[k, p["constraint_met"], p["min_coverage"], p["min_margin"], p["min_confidence"], _f(p["in_domain_acceptance"]),
              _f(p["in_domain_accuracy_among_accepted"]), _f(p["in_domain_wrong_acceptance"]), _f(p["ood_acceptance"])]
             for k, p in cal["alternative_min_acceptance"].items()],
        ),
        "",
        "### Curva de min_confidence (otros umbrales fijos)",
        "",
        markdown_table(
            ["min_confidence", "Aceptación OOF", "Acc. aceptadas OOF", "Incorrectas OOF", "Aceptación OOD"],
            [[p["min_confidence"], _f(p["in_domain_acceptance"]), _f(p["in_domain_accuracy_among_accepted"]), _f(p["in_domain_wrong_acceptance"]), _f(p["ood_acceptance"])]
             for p in cal["curves"]["min_confidence"]],
        ),
        "",
    ]
    pc = cal.get("per_class")
    if pc:
        cc = pc["cross_check"]
        lines += [
            "### Umbral de confianza por clase",
            "",
            f"Validación cruzada interna (mitades de pliegues OOF): coste medio global {cc['mean_cost_global']:.4f} vs por clase "
            f"{cc['mean_cost_per_class']:.4f}; aceptación media {cc['mean_acceptance_global']:.4f} vs {cc['mean_acceptance_per_class']:.4f}. "
            f"Adoptado: **{'sí' if pc['adopted'] else 'no'}**. Candidatos: {pc['candidate_thresholds']}",
            "",
        ]
    ce = ab_["calibration_set_with_final_model"]
    lines += [
        "### Conjunto de calibración con el modelo final (usado para elegir: descriptivo)",
        "",
        markdown_table(["Categoría", "n", "Abstención", "Razón correcta"],
                       [[c, v["n"], _f(v["abstention_rate"]), _f(v["correct_reason_rate"])] for c, v in ce["by_category"].items()]),
        "",
        "### Ejemplos del enunciado (salida real)",
        "",
        markdown_table(["Texto", "accepted", "abstention_reason", "command", "confidence"],
                       [[f"«{p['text']}»", p["accepted"], p["abstention_reason"], p["command"], p["confidence"]] for p in ab_["statement_examples"]]),
        "",
        "## Limitaciones",
        "",
        *[f"- {x}" for x in report["limitations"]],
    ]
    return "\n".join(lines)


def write_report(report: dict[str, Any], base: Path) -> None:
    write_json(base.with_suffix(".json"), report)
    write_markdown(base.with_suffix(".md"), render_markdown(report))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Entrena el motor educativo (TF-IDF + LogisticRegression), versión archivada.")
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--vectorizers", nargs="*", default=None, choices=list(VECTORIZER_GRID))
    parser.add_argument("--normalizers", nargs="*", default=None, choices=list(NORMALIZER_GRID))
    parser.add_argument("--C", nargs="*", type=float, default=None, dest="c_values")
    args = parser.parse_args(argv)
    t0 = time.perf_counter()
    result = run_training(version=args.version, vectorizers=args.vectorizers, c_values=args.c_values, normalizers=args.normalizers)
    elapsed = time.perf_counter() - t0
    rep = result["report"]
    s = rep["summary"]
    print(f"Configuraciones evaluadas: {s['n_configurations']}")
    for r in rep["cv_results"][:8]:
        print(f"  #{r['rank']} {r['config_id']}: f1_macro={r['mean']['f1_macro']:.4f} ± {r['std']['f1_macro']:.4f} acc={r['mean']['accuracy']:.4f}")
    for r in rep["best_per_family"]:
        print(f"  mejor {r['family']}/{r['normalizer']}: {r['config_id']} f1={r['f1_macro_mean']:.4f} ± {r['f1_macro_std']:.4f}")
    for k, v in rep["cv_baselines"].items():
        print(f"  {k}: f1_macro={v['mean']['f1_macro']:.4f} ± {v['std']['f1_macro']:.4f} acc={v['mean']['accuracy']:.4f}")
    print(f"Elegido: {s['selected_config']}  CV f1_macro={s['cv_f1_macro_mean']:.4f} ± {s['cv_f1_macro_std']:.4f} acc={s['cv_accuracy_mean']:.4f} ± {s['cv_accuracy_std']:.4f}")
    tm, tw = s["test_metrics"], s["test_with_abstention"]
    print(f"Test v2: accuracy={tm['accuracy']:.4f} f1_macro={tm['f1_macro']:.4f} | aceptación={tw['acceptance_rate']:.4f} "
          f"acc_aceptadas={_f(tw['accepted_accuracy'])} incorrectas/total={tw['wrong_acceptance_rate']:.4f}")
    print(f"Umbrales: {s['abstention_thresholds']} por clase: {s['abstention_min_confidence_by_class']}")
    print(f"Punto de calibración: {s['calibration_operating_point']}")
    print(f"OOF pares críticos: {rep['oof_confusion']['critical_pairs_classifier']}")
    print(f"Reglas léxicas: { {k: (v['train_in_domain_triggered'], v['calibration_ood_triggered']) for k, v in rep['abstention']['lexical_rules'].items()} }")
    print(f"Artefacto: {result['model_path']}")
    print(f"Tiempo entrenamiento (CV+refit+calibración)={s['training_time_seconds']} s; total={elapsed:.1f} s")


if __name__ == "__main__":
    main()
