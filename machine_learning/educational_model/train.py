"""Entrenamiento del motor educativo (Fase 3).

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.train

Protocolo
---------
1. Selección de modelo SOLO con ``train.csv``: ``StratifiedGroupKFold(5,
   shuffle=True, random_state=42)`` agrupando por ``group_id``
   (``preprocessing.group_kfold_splits``). Cada configuración es un ``Pipeline``
   completo (TF-IDF con ``preprocessor=normalize_text`` + LogisticRegression), así
   que el TF-IDF se ajusta dentro de cada pliegue (``cross_validate``). Métrica
   de selección: ``f1_macro`` (media); desempate: menor desviación y después el
   orden del grid (familia más simple y C menor primero).
2. Refit del mejor pipeline sobre TODO train.
3. Probabilidades fuera de muestra de train (``cross_val_predict`` con los
   mismos pliegues) + conjunto de calibración OOD propio → umbrales de abstención.
4. Evaluación única sobre ``test.csv`` y guardado con ``save_artifact``.
5. Evaluación del artefacto cargado (``evaluate.run_evaluation``) y reporte.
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
from sklearn.metrics import make_scorer, precision_score, recall_score
from sklearn.model_selection import cross_val_predict, cross_validate
from sklearn.pipeline import FeatureUnion, Pipeline

from machine_learning.common.artifacts import dataset_fingerprint, save_artifact, utc_now_iso
from machine_learning.common.paths import (
    EDUCATIONAL_METADATA_FILE,
    EDUCATIONAL_MODEL_FILE,
    EDUCATIONAL_PROCESSED_DIR,
    EDUCATIONAL_RAW,
    EDUCATIONAL_TRAINING_REPORT,
)
from machine_learning.common.reporting import _to_builtin, markdown_table, write_json, write_markdown
from machine_learning.educational_model.abstention import (
    CHAR_GRAM_MIN_LEN,
    MAX_CHARS,
    MAX_SYMBOL_RATIO,
    AbstentionThresholds,
    TextSignals,
    VocabularyView,
    text_signals,
    top2,
)
from machine_learning.educational_model.catalog import CATALOG, check_catalog
from machine_learning.educational_model.evaluate import (
    OOD_CALIBRATION_FILE,
    OOD_EVALUATION_FILE,
    classification_metrics,
    run_evaluation,
)
from machine_learning.educational_model.inference import EducationalPredictor
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    PROVENANCE_NOTE,
    build_vectorizer,
    group_kfold_splits,
)

SEED = 42
MODEL_NAME = "rootquest_educational_intent_classifier"
MODEL_VERSION = "1.0.0"
MAX_ITER = 5000
TEXT_COLUMN = "text"
TARGET_COLUMN = "intent"
TRAIN_FILE = EDUCATIONAL_PROCESSED_DIR / "train.csv"
TEST_FILE = EDUCATIONAL_PROCESSED_DIR / "test.csv"

# ---------------------------------------------------------------------------
# Espacio de búsqueda (3 familias x 2 rangos x 4 valores de C = 24 configuraciones)
# ---------------------------------------------------------------------------

_WORD = {"analyzer": "word"}
_CHAR = {"analyzer": "char_wb"}
VECTORIZER_GRID: dict[str, dict[str, Any]] = {
    "word_1_1": {"family": "word", "parts": {"word": {**_WORD, "ngram_range": (1, 1)}}},
    "word_1_2": {"family": "word", "parts": {"word": {**_WORD, "ngram_range": (1, 2)}}},
    "char_wb_2_4": {"family": "char_wb", "parts": {"char": {**_CHAR, "ngram_range": (2, 4)}}},
    "char_wb_2_5": {"family": "char_wb", "parts": {"char": {**_CHAR, "ngram_range": (2, 5)}}},
    "union_w1_1_c2_4": {
        "family": "word_char_union",
        "parts": {"word": {**_WORD, "ngram_range": (1, 1)}, "char": {**_CHAR, "ngram_range": (2, 4)}},
    },
    "union_w1_2_c2_5": {
        "family": "word_char_union",
        "parts": {"word": {**_WORD, "ngram_range": (1, 2)}, "char": {**_CHAR, "ngram_range": (2, 5)}},
    },
}
C_GRID: tuple[float, ...] = (0.1, 1.0, 10.0, 100.0)
# class_weight: no se explora. Train está casi equilibrado (18-20 frases por
# clase), así que "balanced" apenas cambia los pesos y duplicaría el grid.
CLASS_WEIGHT = None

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

# Abstención: objetivo de rechazo OOD en calibración y rejillas de umbrales.
# Se probaron 0.80/0.85/0.90/0.95 (ver "alternative_targets" en el reporte). Con
# 0.90 el rechazo OOD de calibración sube solo de 46 a 48 frases de 53, pero la
# aceptación en dominio (OOF de train) cae de 0.81 a 0.51, así que se fija 0.85.
TARGET_OOD_REJECTION = 0.85
ALTERNATIVE_TARGETS = (0.80, 0.85, 0.90, 0.95)
COVERAGE_GRID = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7)
MARGIN_GRID = (0.0, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 0.2)
CONFIDENCE_GRID = tuple(round(float(x), 3) for x in np.arange(0.0, 0.601, 0.025))


# ---------------------------------------------------------------------------
# Construcción de pipelines
# ---------------------------------------------------------------------------


def make_vectorizer(name: str) -> Any:
    parts = VECTORIZER_GRID[name]["parts"]
    built = [(part, build_vectorizer(dict(spec))) for part, spec in parts.items()]
    return built[0][1] if len(built) == 1 else FeatureUnion(built)


def make_pipeline(vectorizer: str, C: float, class_weight: Any = CLASS_WEIGHT) -> Pipeline:
    return Pipeline(
        [
            ("tfidf", make_vectorizer(vectorizer)),
            (
                "clf",
                LogisticRegression(C=C, max_iter=MAX_ITER, random_state=SEED, class_weight=class_weight),
            ),
        ]
    )


def make_dummy(strategy: str) -> Pipeline:
    return Pipeline(
        [("tfidf", make_vectorizer("word_1_1")), ("clf", DummyClassifier(strategy=strategy, random_state=SEED))]
    )


def config_grid(vectorizers: Iterable[str] | None = None, c_values: Iterable[float] | None = None) -> list[dict[str, Any]]:
    vecs = list(vectorizers) if vectorizers is not None else list(VECTORIZER_GRID)
    cs = list(c_values) if c_values is not None else list(C_GRID)
    return [
        {
            "config_id": f"{v}__C{c:g}",
            "vectorizer": v,
            "family": VECTORIZER_GRID[v]["family"],
            "C": float(c),
            "class_weight": CLASS_WEIGHT,
        }
        for v in vecs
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


def cross_validate_configs(
    train_df: pd.DataFrame, configs: list[dict[str, Any]], folds: list[tuple[np.ndarray, np.ndarray]]
) -> list[dict[str, Any]]:
    X = train_df[TEXT_COLUMN].astype(str).to_numpy()
    y = train_df[TARGET_COLUMN].astype(str).to_numpy()
    groups = train_df["group_id"].to_numpy()
    results = []
    for order, cfg in enumerate(configs):
        pipe = make_pipeline(cfg["vectorizer"], cfg["C"], cfg["class_weight"])
        scores = cross_validate(pipe, X, y, groups=groups, cv=folds, scoring=SCORING, n_jobs=1, error_score="raise")
        results.append({**cfg, "grid_order": order, **_summarize_cv(scores)})
    return results


def select_best(results: list[dict[str, Any]]) -> dict[str, Any]:
    return min(
        results,
        key=lambda r: (-round(r["mean"][SELECTION_METRIC], 10), round(r["std"][SELECTION_METRIC], 10), r["grid_order"]),
    )


def cross_validate_dummies(train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]]) -> dict[str, Any]:
    X = train_df[TEXT_COLUMN].astype(str).to_numpy()
    y = train_df[TARGET_COLUMN].astype(str).to_numpy()
    out = {}
    for strategy in ("most_frequent", "stratified"):
        scores = cross_validate(make_dummy(strategy), X, y, groups=train_df["group_id"].to_numpy(), cv=folds, scoring=SCORING)
        out[f"dummy_{strategy}"] = _summarize_cv(scores)
    return out


def fold_group_check(train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, int]]:
    g = train_df["group_id"].to_numpy()
    return [
        {
            "fold": k,
            "n_fit": int(len(fit)),
            "n_val": int(len(val)),
            "shared_groups": len(set(g[fit]) & set(g[val])),
        }
        for k, (fit, val) in enumerate(folds)
    ]


# ---------------------------------------------------------------------------
# Abstención: señales fuera de muestra y selección de umbrales
# ---------------------------------------------------------------------------


def _signal_rows(signals: list[TextSignals], proba: np.ndarray | None) -> pd.DataFrame:
    rows = []
    for i, s in enumerate(signals):
        p1, p2 = top2(proba[i]) if (proba is not None and s.pre_reason is None) else (0.0, 0.0)
        rows.append(
            {
                "pre": s.pre_reason is not None,
                "negation": s.negation,
                "multi": s.multi_action,
                "coverage": s.coverage,
                "p1": p1,
                "margin": p1 - p2,
            }
        )
    return pd.DataFrame(rows)


def out_of_fold_signals(
    best: Pipeline, train_df: pd.DataFrame, folds: list[tuple[np.ndarray, np.ndarray]], classes: list[str]
) -> tuple[pd.DataFrame, np.ndarray]:
    """Probabilidades OOF (``cross_val_predict``) + cobertura con el vocabulario de cada pliegue."""
    X = train_df[TEXT_COLUMN].astype(str).to_numpy()
    y = train_df[TARGET_COLUMN].astype(str).to_numpy()
    proba = cross_val_predict(clone(best), X, y, groups=train_df["group_id"].to_numpy(), cv=folds, method="predict_proba")
    signals: list[TextSignals | None] = [None] * len(X)
    for fit_idx, val_idx in folds:
        fold_model = clone(best).fit(X[fit_idx], y[fit_idx])
        if list(fold_model.classes_) != classes:
            raise ValueError("Pliegue sin todas las clases")
        vocab = VocabularyView.from_pipeline(fold_model)
        for i in val_idx:
            signals[i] = text_signals(X[i], vocab)
    df = _signal_rows(signals, proba)  # type: ignore[arg-type]
    df["correct"] = np.array(classes)[proba.argmax(axis=1)] == y
    return df, proba


def ood_signals(pipeline: Pipeline, ood_df: pd.DataFrame) -> pd.DataFrame:
    vocab = VocabularyView.from_pipeline(pipeline)
    texts = ood_df["text"].astype(str).tolist()
    signals = [text_signals(t, vocab) for t in texts]
    valid = [i for i, s in enumerate(signals) if s.pre_reason is None]
    proba = np.zeros((len(texts), len(pipeline.classes_)))
    if valid:
        proba[valid] = pipeline.predict_proba([texts[i] for i in valid])
    return _signal_rows(signals, proba)


def _abstain_mask(sig: pd.DataFrame, cov: float, margin: float, conf: float) -> np.ndarray:
    return (
        sig["pre"].to_numpy()
        | sig["negation"].to_numpy()
        | (sig["coverage"].to_numpy() < cov)
        | sig["multi"].to_numpy()
        | (sig["margin"].to_numpy() < margin)
        | (sig["p1"].to_numpy() < conf)
    )


def _operating_point(ind: pd.DataFrame, ood: pd.DataFrame, cov: float, margin: float, conf: float) -> dict[str, float]:
    a_in = _abstain_mask(ind, cov, margin, conf)
    a_ood = _abstain_mask(ood, cov, margin, conf)
    correct = ind["correct"].to_numpy()
    accepted = ~a_in
    return {
        "min_coverage": cov,
        "min_margin": margin,
        "min_confidence": conf,
        "in_domain_acceptance": float(accepted.mean()),
        "in_domain_correct_acceptance": float((accepted & correct).mean()),
        "in_domain_accuracy_among_accepted": float(correct[accepted].mean()) if accepted.any() else None,
        "ood_rejection": float(a_ood.mean()),
    }


def _best_for_target(points: list[dict[str, Any]], target: float) -> tuple[dict[str, Any], bool]:
    feasible = [p for p in points if p["ood_rejection"] >= target]
    if feasible:
        return max(
            feasible,
            key=lambda p: (p["in_domain_correct_acceptance"], p["ood_rejection"], -p["min_confidence"], -p["min_margin"], -p["min_coverage"]),
        ), True
    return max(
        points,
        key=lambda p: (p["ood_rejection"], p["in_domain_correct_acceptance"], -p["min_confidence"], -p["min_margin"], -p["min_coverage"]),
    ), False


def select_thresholds(ind: pd.DataFrame, ood: pd.DataFrame, target: float = TARGET_OOD_REJECTION) -> dict[str, Any]:
    """Maximiza la aceptación correcta en dominio (OOF train) con rechazo OOD >= ``target``.

    Desempate: mayor rechazo OOD y después umbrales más bajos. Si ningún punto
    alcanza el objetivo, se elige el de mayor rechazo OOD (y luego mayor
    aceptación correcta) y se marca ``target_met=False``.
    """
    points = [
        _operating_point(ind, ood, c, m, t) for c in COVERAGE_GRID for m in MARGIN_GRID for t in CONFIDENCE_GRID
    ]
    best, target_met = _best_for_target(points, target)
    n_feasible = sum(p["ood_rejection"] >= target for p in points)
    alternatives = {}
    for alt in ALTERNATIVE_TARGETS:
        point, met = _best_for_target(points, alt)
        alternatives[f"{alt:.2f}"] = {**point, "target_met": met}
    # Curvas: variar un umbral dejando los otros dos en el valor elegido.
    c0, m0, t0 = best["min_coverage"], best["min_margin"], best["min_confidence"]
    curves = {
        "min_confidence": [_operating_point(ind, ood, c0, m0, t) for t in CONFIDENCE_GRID],
        "min_margin": [_operating_point(ind, ood, c0, m, t0) for m in MARGIN_GRID],
        "min_coverage": [_operating_point(ind, ood, c, m0, t0) for c in COVERAGE_GRID],
    }
    # Solo reglas léxicas/previas (sin umbrales) como referencia.
    rules_only = _operating_point(ind, ood, 0.0, 0.0, 0.0)
    # Frontera de Pareto (aceptación correcta vs rechazo OOD) del grid completo.
    pareto: dict[float, dict[str, float]] = {}
    for p in points:
        key = round(p["ood_rejection"], 6)
        if key not in pareto or p["in_domain_correct_acceptance"] > pareto[key]["in_domain_correct_acceptance"]:
            pareto[key] = p
    return {
        "selected": best,
        "target_ood_rejection": target,
        "target_met": target_met,
        "n_grid_points": len(points),
        "n_feasible": n_feasible,
        "alternative_targets": alternatives,
        "rules_only_reference": rules_only,
        "curves": curves,
        "best_correct_acceptance_by_ood_rejection": [pareto[k] for k in sorted(pareto)],
    }


# ---------------------------------------------------------------------------
# Entrenamiento completo
# ---------------------------------------------------------------------------

LIMITATIONS = [
    "Dataset reducido: 240 frases (tras deduplicar) y 10 intents; todas redactadas para el proyecto, la mitad variantes sintéticas.",
    "Test pequeño (48 frases, 4-6 por clase) y ya inspeccionado parcialmente en la Fase 2: sus métricas tienen mucha varianza y son algo optimistas.",
    "El modelo solo identifica el comando base: no extrae parámetros (nombres de archivo, rutas, opciones).",
    "La probabilidad de LogisticRegression no garantiza que la entrada pertenezca al dominio: siempre reparte probabilidad entre las 10 clases. La abstención combina reglas léxicas y una cobertura de vocabulario heurística.",
    "Los conjuntos OOD de calibración y evaluación son pequeños, sintéticos y redactados a mano; sus métricas no representan el tráfico real de estudiantes.",
    "Las reglas de negación y multiacción son léxicas (español) y pueden fallar con formulaciones no previstas.",
    "Frases sintéticas: el rendimiento con texto real de estudiantes puede ser menor.",
]


def run_training(
    train_path: Path = TRAIN_FILE,
    test_path: Path = TEST_FILE,
    raw_path: Path = EDUCATIONAL_RAW,
    calibration_path: Path = OOD_CALIBRATION_FILE,
    ood_eval_path: Path = OOD_EVALUATION_FILE,
    model_path: Path = EDUCATIONAL_MODEL_FILE,
    metadata_path: Path = EDUCATIONAL_METADATA_FILE,
    report_base: Path | None = EDUCATIONAL_TRAINING_REPORT,
    vectorizers: Iterable[str] | None = None,
    c_values: Iterable[float] | None = None,
) -> dict[str, Any]:
    """Ejecuta el protocolo completo. Devuelve ``{"pipeline", "metadata", "report", "cv_results", "folds"}``."""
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
    configs = config_grid(vectorizers, c_values)
    cv_results = cross_validate_configs(train_df, configs, folds)
    best_cfg = select_best(cv_results)
    dummies_cv = cross_validate_dummies(train_df, folds)
    t_cv = time.perf_counter() - t0

    # 2. Refit en todo train
    pipeline = make_pipeline(best_cfg["vectorizer"], best_cfg["C"], best_cfg["class_weight"])
    X_train = train_df[TEXT_COLUMN].astype(str).to_numpy()
    y_train = train_df[TARGET_COLUMN].astype(str).to_numpy()
    pipeline.fit(X_train, y_train)
    if list(pipeline.classes_) != classes:
        raise ValueError("Clases del modelo distintas de las esperadas")

    # 3. Umbrales de abstención: OOF de train + calibración OOD (nunca test)
    ind_signals, _ = out_of_fold_signals(pipeline, train_df, folds, classes)
    ood_cal_signals = ood_signals(pipeline, calib_df)
    selection = select_thresholds(ind_signals, ood_cal_signals)
    sel = selection["selected"]
    thresholds = AbstentionThresholds(sel["min_coverage"], sel["min_margin"], sel["min_confidence"])
    t_fit = time.perf_counter() - t0

    # 4. Evaluación única en test (en memoria) para los metadatos
    y_test = test_df[TARGET_COLUMN].astype(str).tolist()
    test_pred = pipeline.predict(test_df[TEXT_COLUMN].astype(str).to_numpy()).tolist()
    test_metrics = classification_metrics(y_test, test_pred, classes)

    hyper = {
        "vectorizer": best_cfg["vectorizer"],
        "vectorizer_family": best_cfg["family"],
        "vectorizer_parts": VECTORIZER_GRID[best_cfg["vectorizer"]]["parts"],
        "tfidf_common": {
            "preprocessor": "preprocessing.normalize_text (fold_accents=True, keep_enye=True)",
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
    cv_best = {"mean": best_cfg["mean"], "std": best_cfg["std"]}
    abstention_meta = {
        "thresholds": thresholds.to_dict(),
        "rules_order": [
            "empty_input: texto vacío o solo espacios",
            f"invalid_input: > {MAX_CHARS} caracteres, sin letras, > {int(MAX_SYMBOL_RATIO * 100)} % de símbolos o ningún fragmento alfabético con aspecto de palabra",
            "out_of_scope: negación explícita de una acción o cobertura de vocabulario < min_coverage",
            "ambiguous: >= 2 acciones distintas coordinadas o margen top1-top2 < min_margin",
            "low_confidence: probabilidad máxima < min_confidence",
        ],
        "coverage_definition": (
            "Media, sobre las palabras de contenido (solo letras, fuera de STOPWORDS; rutas y nombres de archivo excluidos), "
            f"de: 1 si la palabra está en el vocabulario de palabras del TF-IDF; si no, fracción de sus n-gramas char_wb de longitud >= {CHAR_GRAM_MIN_LEN} "
            "presentes en el vocabulario (si el vectorizador tiene parte de caracteres). Sin palabras de contenido = 0."
        ),
        "criterion": (
            f"Rejilla de {selection['n_grid_points']} combinaciones. Se maximiza la tasa de aceptación correcta en dominio "
            "(aceptada y bien clasificada) sobre probabilidades fuera de muestra de train (cross_val_predict, mismos 5 pliegues por grupos), "
            f"sujeta a rechazar >= {int(TARGET_OOD_REJECTION * 100)} % del conjunto de calibración OOD (ood_calibration.csv). "
            "Desempate: mayor rechazo OOD y umbrales más bajos. Se compararon los objetivos 0.80/0.85/0.90/0.95: con 0.90 la aceptación "
            "en dominio OOF cae de 0.81 a 0.51 para rechazar solo 2 frases OOD más (48/53 frente a 46/53), por eso se fijó 0.85. test.csv NO se usa."
        ),
        "target_ood_rejection": TARGET_OOD_REJECTION,
        "target_met": selection["target_met"],
        "calibration_operating_point": sel,
        "warning": "La probabilidad de LogisticRegression no garantiza que la entrada esté en el dominio.",
    }
    metadata = {
        "name": MODEL_NAME,
        "version": MODEL_VERSION,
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
        "abstention_datasets": dataset_fingerprint(calibration_path, ood_eval_path),
        "metrics": {
            "selection_metric": SELECTION_METRIC,
            "cv": cv_best,
            "test": test_metrics,
            "cv_baselines": {k: {"mean": v["mean"], "std": v["std"]} for k, v in dummies_cv.items()},
        },
        "abstention": abstention_meta,
        "data_provenance": (
            PROVENANCE_NOTE
            + " Conjuntos de abstención (ood_calibration.csv y ood_evaluation.csv): frases sintéticas redactadas a mano "
            "(source='synthetic_handwritten_ood'), fuera de dominio, negadas, multiacción, vagas o basura."
        ),
        "limitations": LIMITATIONS,
    }
    saved_meta = save_artifact(pipeline, model_path, metadata, metadata_path)

    # 5. Evaluación del artefacto CARGADO (verifica hash y reproduce la inferencia)
    predictor = EducationalPredictor.from_files(model_path, metadata_path)
    evaluation = run_evaluation(predictor, train_path, test_path, ood_eval_path)
    if abs(evaluation["test"]["metrics"]["f1_macro"] - test_metrics["f1_macro"]) > 1e-12:
        raise RuntimeError("El artefacto cargado no reproduce las métricas en memoria")
    calib_eval = {
        "n": int(len(calib_df)),
        "rows": [
            {"text": t, "category": c, "expected_reason": e, **{k: v for k, v in predictor.predict(t).items() if k in ("accepted", "abstention_reason", "confidence")}}
            for t, c, e in zip(calib_df["text"], calib_df["category"], calib_df["expected_reason"])
        ],
    }
    calib_eval["abstention_rate"] = float(np.mean([not r["accepted"] for r in calib_eval["rows"]]))
    calib_eval["reason_match_rate"] = float(np.mean([r["abstention_reason"] == r["expected_reason"] for r in calib_eval["rows"]]))
    elapsed = time.perf_counter() - t0

    report = build_report(
        best_cfg, cv_results, dummies_cv, folds, train_df, hyper, saved_meta, selection, calib_eval, evaluation,
        timing={"cv_seconds": t_cv, "train_and_calibration_seconds": t_fit, "total_seconds_including_evaluation": elapsed},
    )
    if report_base is not None:
        write_report(report, report_base)
    return {"pipeline": pipeline, "metadata": saved_meta, "report": report, "cv_results": cv_results, "folds": folds}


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
    calib_eval: dict[str, Any],
    evaluation: dict[str, Any],
    timing: dict[str, float],
) -> dict[str, Any]:
    test = evaluation["test"]["metrics"]
    ranking = sorted(cv_results, key=lambda r: (-r["mean"][SELECTION_METRIC], r["std"][SELECTION_METRIC], r["grid_order"]))
    summary = {
        "model": meta["name"],
        "version": meta["version"],
        "algorithm": meta["algorithm"],
        "selected_config": best_cfg["config_id"],
        "hyperparameters": {"vectorizer": hyper["vectorizer"], "C": hyper["C"], "class_weight": hyper["class_weight"]},
        "selection_metric": SELECTION_METRIC,
        "cv_f1_macro_mean": best_cfg["mean"]["f1_macro"],
        "cv_f1_macro_std": best_cfg["std"]["f1_macro"],
        "cv_accuracy_mean": best_cfg["mean"]["accuracy"],
        "cv_accuracy_std": best_cfg["std"]["accuracy"],
        "test_metrics": test,
        "baselines": {
            "cv": {k: {"f1_macro_mean": v["mean"]["f1_macro"], "f1_macro_std": v["std"]["f1_macro"], "accuracy_mean": v["mean"]["accuracy"]} for k, v in dummies_cv.items()},
            "test": {k: {"accuracy": v["accuracy"], "f1_macro": v["f1_macro"]} for k, v in evaluation["test_baselines"].items()},
        },
        "abstention_thresholds": meta["abstention"]["thresholds"],
        "ood_evaluation_abstention_rate": evaluation["abstention_evaluation"]["ood_evaluation"]["abstention_rate"],
        "test_acceptance_rate_descriptive": evaluation["abstention_evaluation"]["test_acceptance_descriptive"]["acceptance_rate"],
        "n_configurations": len(cv_results),
        "training_time_seconds": round(timing["train_and_calibration_seconds"], 3),
    }
    return _to_builtin(
        {
            "summary": summary,
            "protocol": {
                "cv": "StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42) sobre train, agrupado por group_id (preprocessing.group_kfold_splits)",
                "pipeline_in_cv": "Pipeline completo (TF-IDF + LogisticRegression) re-ajustado en cada pliegue con cross_validate",
                "selection": "media de f1_macro; desempate: menor std y orden del grid",
                "refit": "mejor configuración re-ajustada en todo train.csv",
                "test_usage": "una única evaluación final; no se usa para elegir hiperparámetros ni umbrales",
                "fold_group_check": fold_group_check(train_df, folds),
                "class_weight_note": "No se explora class_weight: train está casi equilibrado.",
                "class_counts_train": {str(k): int(v) for k, v in train_df[TARGET_COLUMN].value_counts().sort_index().items()},
            },
            "search_space": {
                "vectorizers": {k: v for k, v in VECTORIZER_GRID.items() if k in {r["vectorizer"] for r in cv_results}},
                "C": sorted({r["C"] for r in cv_results}),
                "n_configurations": len(cv_results),
            },
            "cv_results": [
                {
                    "rank": i + 1,
                    "config_id": r["config_id"],
                    "vectorizer": r["vectorizer"],
                    "family": r["family"],
                    "C": r["C"],
                    "mean": r["mean"],
                    "std": r["std"],
                }
                for i, r in enumerate(ranking)
            ],
            "best_model_per_fold": best_cfg["per_fold"],
            "cv_baselines": dummies_cv,
            "test_evaluation": evaluation["test"],
            "test_baselines": evaluation["test_baselines"],
            "abstention": {
                "thresholds": meta["abstention"]["thresholds"],
                "criterion": meta["abstention"]["criterion"],
                "rules_order": meta["abstention"]["rules_order"],
                "coverage_definition": meta["abstention"]["coverage_definition"],
                "warning": meta["abstention"]["warning"],
                "calibration": {
                    "data": "OOF de train (cross_val_predict) + ood_calibration.csv",
                    **{k: v for k, v in selection.items()},
                    "calibration_set_with_final_model": calib_eval,
                },
                "evaluation": evaluation["abstention_evaluation"],
            },
            "timing_seconds": timing,
            "metadata_ref": {"artifact": meta["artifact"], "trained_at": meta["trained_at"], "datasets": meta["datasets"]},
            "limitations": meta["limitations"],
        }
    )


def _f(x: Any) -> str:
    return "—" if x is None else f"{x:.4f}"


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    tm = s["test_metrics"]
    lines = [
        "# Reporte de entrenamiento: motor educativo",
        "",
        f"Modelo `{s['model']}` v{s['version']}: {s['algorithm']}. Configuración elegida: `{s['selected_config']}`.",
        f"Generado: {report['metadata_ref']['trained_at']}. Solo datos medidos.",
        "",
        "## Resumen",
        "",
        f"- F1 macro en CV (5 pliegues por grupos, solo train): **{s['cv_f1_macro_mean']:.4f} ± {s['cv_f1_macro_std']:.4f}**",
        f"- Accuracy en CV: {s['cv_accuracy_mean']:.4f} ± {s['cv_accuracy_std']:.4f}",
        f"- Test (n={tm['n']}): accuracy {tm['accuracy']:.4f}, balanced accuracy {tm['balanced_accuracy']:.4f}, "
        f"F1 macro {tm['f1_macro']:.4f}, F1 weighted {tm['f1_weighted']:.4f}",
        f"- Umbrales de abstención: {s['abstention_thresholds']}",
        f"- Abstención en OOD de evaluación: {s['ood_evaluation_abstention_rate']:.4f}; aceptación en test (descriptiva): {s['test_acceptance_rate_descriptive']:.4f}",
        f"- Tiempo de entrenamiento (CV + refit + calibración): {s['training_time_seconds']} s",
        "",
        "## Configuraciones evaluadas (CV, media ± desviación)",
        "",
        markdown_table(
            ["#", "Config", "Familia", "C", "F1 macro", "Accuracy", "Bal. acc."],
            [
                [
                    r["rank"],
                    r["config_id"],
                    r["family"],
                    r["C"],
                    f"{r['mean']['f1_macro']:.4f} ± {r['std']['f1_macro']:.4f}",
                    f"{r['mean']['accuracy']:.4f} ± {r['std']['accuracy']:.4f}",
                    f"{r['mean']['balanced_accuracy']:.4f} ± {r['std']['balanced_accuracy']:.4f}",
                ]
                for r in report["cv_results"]
            ],
        ),
        "",
        "### Baselines en CV",
        "",
        markdown_table(
            ["Baseline", "F1 macro", "Accuracy"],
            [
                [k, f"{v['mean']['f1_macro']:.4f} ± {v['std']['f1_macro']:.4f}", f"{v['mean']['accuracy']:.4f} ± {v['std']['accuracy']:.4f}"]
                for k, v in report["cv_baselines"].items()
            ],
        ),
        "",
        "### Mejor modelo por pliegue",
        "",
        markdown_table(
            ["Métrica", *[f"Pliegue {i}" for i in range(len(report["best_model_per_fold"]["f1_macro"]))]],
            [[m, *[f"{x:.4f}" for x in v]] for m, v in report["best_model_per_fold"].items()],
        ),
        "",
        "## Test (evaluación única)",
        "",
        markdown_table(["Métrica", "Modelo", *report["test_baselines"].keys()],
                       [[m, _f(tm[m]), *[_f(b[m]) for b in report["test_baselines"].values()]] for m in tm if m != "n"]),
        "",
        "### Por clase",
        "",
        markdown_table(
            ["Intent", "Precision", "Recall", "F1", "Soporte"],
            [[c, _f(v["precision"]), _f(v["recall"]), _f(v["f1-score"]), v["support"]] for c, v in report["test_evaluation"]["per_class"].items()],
        ),
        "",
        "### Matriz de confusión (filas = real, columnas = predicho)",
        "",
    ]
    cm = report["test_evaluation"]["confusion_matrix"]
    short = [lab[:12] for lab in cm["labels"]]
    lines.append(markdown_table(["real \\ pred", *short], [[lab, *row] for lab, row in zip(cm["labels"], cm["matrix"])]))
    lines += ["", "### Pares más confundidos", ""]
    pairs = report["test_evaluation"]["most_confused_pairs"]
    if not pairs:
        lines.append("Sin errores en test.")
    for p in pairs:
        lines.append(f"- `{p['true']}` → `{p['predicted']}` ({p['count']}): " + "; ".join(
            f"«{e['text']}» (p_pred={e['p_predicted']}, p_real={e['p_true']})" for e in p["examples"]))
    ab = report["abstention"]
    cal = ab["calibration"]
    sel = cal["selected"]
    lines += [
        "",
        "## Abstención",
        "",
        f"> {ab['warning']}",
        "",
        f"Umbrales: `{ab['thresholds']}`.",
        "",
        f"Criterio: {ab['criterion']}",
        "",
        "Orden de reglas: " + " → ".join(r.split(":")[0] for r in ab["rules_order"]),
        "",
        f"Cobertura: {ab['coverage_definition']}",
        "",
        f"- Punto elegido (calibración): aceptación correcta en dominio OOF {sel['in_domain_correct_acceptance']:.4f}, "
        f"aceptación en dominio {sel['in_domain_acceptance']:.4f}, rechazo OOD calibración {sel['ood_rejection']:.4f} "
        f"(objetivo {cal['target_ood_rejection']}, cumplido: {cal['target_met']})",
        f"- Solo reglas sin umbral: aceptación correcta {cal['rules_only_reference']['in_domain_correct_acceptance']:.4f}, "
        f"rechazo OOD {cal['rules_only_reference']['ood_rejection']:.4f}",
        "",
        "### Objetivos de rechazo OOD probados",
        "",
        markdown_table(
            ["Objetivo", "Cumplido", "min_coverage", "min_margin", "min_confidence", "Aceptación correcta (OOF)", "Aceptación (OOF)", "Rechazo OOD calibración"],
            [[k, p["target_met"], p["min_coverage"], p["min_margin"], p["min_confidence"], _f(p["in_domain_correct_acceptance"]), _f(p["in_domain_acceptance"]), _f(p["ood_rejection"])]
             for k, p in cal["alternative_targets"].items()],
        ),
        "",
        "### Curva de min_confidence (otros umbrales fijos)",
        "",
        markdown_table(
            ["min_confidence", "Aceptación correcta (OOF)", "Aceptación (OOF)", "Rechazo OOD calibración"],
            [[p["min_confidence"], _f(p["in_domain_correct_acceptance"]), _f(p["in_domain_acceptance"]), _f(p["ood_rejection"])] for p in cal["curves"]["min_confidence"]],
        ),
        "",
        "### Curva de min_coverage (otros umbrales fijos)",
        "",
        markdown_table(
            ["min_coverage", "Aceptación correcta (OOF)", "Aceptación (OOF)", "Rechazo OOD calibración"],
            [[p["min_coverage"], _f(p["in_domain_correct_acceptance"]), _f(p["in_domain_acceptance"]), _f(p["ood_rejection"])] for p in cal["curves"]["min_coverage"]],
        ),
        "",
    ]
    ev = ab["evaluation"]["ood_evaluation"]
    lines += [
        "### Evaluación OOD (ood_evaluation.csv, no usado para elegir)",
        "",
        f"- n={ev['n']}, tasa de abstención {ev['abstention_rate']:.4f}, razón esperada {ev['reason_match_rate']:.4f}, "
        f"negaciones que recomiendan `rm`: {ev['negation_recommends_rm']}",
        "",
        markdown_table(["Categoría", "n", "Abstención", "Razón esperada"],
                       [[c, v["n"], _f(v["abstention_rate"]), _f(v["reason_match_rate"])] for c, v in ev["by_category"].items()]),
        "",
        "Aceptadas por error: " + ("; ".join(f"«{r['text']}» → `{r['command']}` ({r['confidence']})" for r in ev["accepted_examples"]) or "ninguna"),
        "",
        "### Ejemplos del enunciado (salida real)",
        "",
        markdown_table(
            ["Texto", "accepted", "abstention_reason", "command", "confidence", "top candidato"],
            [
                [f"«{p['text']}»", p["accepted"], p["abstention_reason"], p["command"], p["confidence"],
                 p["candidates"][0]["intent"] if p["candidates"] else None]
                for p in ab["evaluation"]["statement_examples"]
            ],
        ),
        "",
    ]
    acc = ab["evaluation"]["test_acceptance_descriptive"]
    lines += [
        f"Test (descriptivo, no usado para elegir umbrales): aceptación {acc['acceptance_rate']:.4f}, "
        f"aceptadas y correctas {acc['accepted_and_correct_rate']:.4f}, accuracy entre aceptadas {_f(acc['accuracy_among_accepted'])}. "
        f"Razones: {acc['reasons']}",
        "",
        "## Limitaciones",
        "",
        *[f"- {x}" for x in report["limitations"]],
    ]
    return "\n".join(lines)


def write_report(report: dict[str, Any], base: Path = EDUCATIONAL_TRAINING_REPORT) -> None:
    write_json(base.with_suffix(".json"), report)
    write_markdown(base.with_suffix(".md"), render_markdown(report))


def update_report_evaluation(evaluation: dict[str, Any], base: Path = EDUCATIONAL_TRAINING_REPORT) -> None:
    """Reescribe las secciones de evaluación del reporte (lo usa ``evaluate --write-report``)."""
    import json

    path = base.with_suffix(".json")
    report = json.loads(path.read_text(encoding="utf-8"))
    report["test_evaluation"] = evaluation["test"]
    report["test_baselines"] = evaluation["test_baselines"]
    report["abstention"]["evaluation"] = evaluation["abstention_evaluation"]
    report["summary"]["test_metrics"] = evaluation["test"]["metrics"]
    write_report(_to_builtin(report), base)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Entrena el motor educativo (TF-IDF + LogisticRegression).")
    parser.add_argument("--vectorizers", nargs="*", default=None, choices=list(VECTORIZER_GRID))
    parser.add_argument("--C", nargs="*", type=float, default=None, dest="c_values")
    args = parser.parse_args(argv)
    t0 = time.perf_counter()
    result = run_training(vectorizers=args.vectorizers, c_values=args.c_values)
    elapsed = time.perf_counter() - t0
    s = result["report"]["summary"]
    print(f"Configuraciones evaluadas: {s['n_configurations']}")
    for r in result["report"]["cv_results"][:5]:
        print(f"  #{r['rank']} {r['config_id']}: f1_macro={r['mean']['f1_macro']:.4f} ± {r['std']['f1_macro']:.4f}")
    for k, v in result["report"]["cv_baselines"].items():
        print(f"  {k}: f1_macro={v['mean']['f1_macro']:.4f} ± {v['std']['f1_macro']:.4f}")
    print(f"Elegido: {s['selected_config']}  CV f1_macro={s['cv_f1_macro_mean']:.4f} ± {s['cv_f1_macro_std']:.4f}")
    tm = s["test_metrics"]
    print(f"Test: accuracy={tm['accuracy']:.4f} f1_macro={tm['f1_macro']:.4f} balanced_accuracy={tm['balanced_accuracy']:.4f}")
    print(f"Umbrales: {s['abstention_thresholds']}")
    print(f"OOD evaluación abstención={s['ood_evaluation_abstention_rate']:.4f}")
    print(f"Tiempo entrenamiento (CV+refit+calibración)={s['training_time_seconds']} s; total con evaluación y reporte={elapsed:.2f} s")


if __name__ == "__main__":
    main()
