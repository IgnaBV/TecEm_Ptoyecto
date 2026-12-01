"""Entrenamiento del motor adaptativo (Fase 3).

Flujo:

1. Particiones ``GroupKFold(n_splits=5)`` por ``student_id`` calculadas UNA vez sobre
   train y compartidas por todos los modelos y variantes.
2. CV de ``DummyRegressor(median)``, ``LinearRegression`` y un grid de
   ``GradientBoostingRegressor`` en dos variantes de features (A: 8, B: 7 sin
   ``ranking_percentile``). Métrica de selección: MAE.
3. Comparación pareada A/B por fold y regla de decisión documentada.
4. Selección del mejor modelo de la variante elegida, refit sobre todo train y
   evaluación ÚNICA sobre test (``evaluate.evaluate_test``).
5. Artefacto (``save_artifact``) y reporte ``reports/adaptive_training_report.{json,md}``.

El test solo se usa en el paso 4: no interviene en ninguna decisión.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.train
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold, ParameterGrid

from machine_learning.adaptive_model import evaluate as ev
from machine_learning.adaptive_model import report as rp
from machine_learning.adaptive_model.models import (
    ALGORITHMS,
    GBR_GRID,
    GROUP_COLUMN,
    MODEL_NAME,
    MODEL_VERSION,
    QUICK_GBR_GRID,
    RANKING_EXCLUSION_REASON,
    RANKING_FEATURE,
    SEED,
    TARGET_MAX,
    TARGET_MIN,
    VARIANT_DESCRIPTIONS,
    VARIANTS,
    assert_safe_features,
    build_model,
    clip_predictions,
    regression_metrics,
)
from machine_learning.adaptive_model.preprocessing import EXCLUDED_COLUMNS, FEATURE_COLUMNS, TARGET_COLUMN
from machine_learning.common.artifacts import (
    dataset_fingerprint,
    dependency_versions,
    save_artifact,
    utc_now_iso,
)
from machine_learning.common.paths import (
    ADAPTIVE_METADATA_FILE,
    ADAPTIVE_MODEL_FILE,
    ADAPTIVE_PROCESSED_DIR,
    ADAPTIVE_RAW,
    ADAPTIVE_TRAINING_REPORT,
)

N_SPLITS = 5
CV_METRICS = ("mae", "rmse", "r2", "medae", "bias", "mae_clipped")
# Regla A/B: A solo se elige si su mejora media de MAE es >= 1 desviación estándar
# de las diferencias por fold Y >= 2 % del MAE de B.
AB_MIN_STD_UNITS = 1.0
AB_MIN_RELATIVE_GAIN = 0.02
TARGET_BINS: list[tuple[str, int, int]] = [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10)]

def build_limitations(train_df: pd.DataFrame, test_df: pd.DataFrame) -> list[str]:
    n_tr = int((train_df[TARGET_COLUMN] >= 6).sum())
    n_te = int((test_df[TARGET_COLUMN] >= 6).sum())
    return [
        "Datos SINTÉTICOS: el modelo se entrenó y evaluó con una simulación, no con estudiantes reales.",
        "El objetivo está censurado en 10: un 10 significa '10 o más intentos'; el modelo no puede distinguir "
        "valores mayores.",
        "No hay validación con estudiantes reales; las métricas pueden no trasladarse a producción.",
        "La predicción de intentos no implica ninguna recompensa: la política de recompensas es un servicio "
        "posterior e independiente.",
        f"La cola alta (6-10 intentos) tiene pocos ejemplos ({n_tr} en train, {n_te} en test); los errores en "
        "ese tramo son grandes y poco estables.",
    ]


# ---------------------------------------------------------------------------
# Datos y particiones
# ---------------------------------------------------------------------------
def load_split(processed_dir: Path = ADAPTIVE_PROCESSED_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_csv(processed_dir / "train.csv"), pd.read_csv(processed_dir / "test.csv")


def features_for(variant: str) -> list[str]:
    feats = list(VARIANTS[variant])
    assert_safe_features(feats)
    return feats


def make_cv_splits(train_df: pd.DataFrame, n_splits: int = N_SPLITS) -> list[tuple[np.ndarray, np.ndarray]]:
    """Particiones por estudiante. Se calculan una vez y se reutilizan en todo el CV."""
    splitter = GroupKFold(n_splits=n_splits)
    return list(splitter.split(train_df, train_df[TARGET_COLUMN], groups=train_df[GROUP_COLUMN]))


def describe_splits(train_df: pd.DataFrame, splits: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, Any]]:
    out = []
    for i, (tr, va) in enumerate(splits):
        s_tr, s_va = set(train_df[GROUP_COLUMN].iloc[tr]), set(train_df[GROUP_COLUMN].iloc[va])
        y_va = train_df[TARGET_COLUMN].iloc[va]
        out.append({
            "fold": i,
            "n_train_rows": len(tr),
            "n_val_rows": len(va),
            "n_train_students": len(s_tr),
            "n_val_students": len(s_va),
            "shared_students": len(s_tr & s_va),
            "val_rows_target_ge_6": int((y_va >= 6).sum()),
        })
    return out


# ---------------------------------------------------------------------------
# Validación cruzada
# ---------------------------------------------------------------------------
def _summarize_folds(per_fold: list[dict[str, float]]) -> dict[str, Any]:
    mean = {m: float(np.mean([f[m] for f in per_fold])) for m in CV_METRICS}
    std = {m: float(np.std([f[m] for f in per_fold], ddof=1)) for m in CV_METRICS}
    return {"per_fold": per_fold, "mean": mean, "std": std}


def cross_validate_model(
    algorithm_id: str,
    params: dict[str, Any],
    X: pd.DataFrame,
    y: pd.Series,
    splits: list[tuple[np.ndarray, np.ndarray]],
    seed: int = SEED,
) -> tuple[dict[str, Any], np.ndarray]:
    """CV con particiones fijas; devuelve métricas por fold y predicciones fuera de fold."""
    oof = np.full(len(y), np.nan)
    per_fold = []
    for tr, va in splits:
        model = clone(build_model(algorithm_id, params, seed))
        model.fit(X.iloc[tr], y.iloc[tr])
        pred = model.predict(X.iloc[va])
        oof[va] = pred
        met = regression_metrics(y.iloc[va], pred)
        met["mae_clipped"] = float(mean_absolute_error(y.iloc[va], clip_predictions(pred)))
        met["pred_std"] = float(np.std(pred))
        per_fold.append(met)
    summary = _summarize_folds(per_fold)
    summary["degenerate"] = is_degenerate(summary)
    return summary, oof


DEGENERATE_RULE = (
    "Una configuración es DEGENERADA si en todos los folds predice una constante (desviación de sus "
    "predicciones < 1e-9). Equivale al Dummy y no usa las features, así que no puede representar al GBR ni "
    "servir para comparar variantes de features."
)


def is_degenerate(cv: dict[str, Any]) -> bool:
    return all(f["pred_std"] < 1e-9 for f in cv["per_fold"])


def cv_permutation_importance(
    algorithm_id: str,
    params: dict[str, Any],
    X: pd.DataFrame,
    y: pd.Series,
    splits: list[tuple[np.ndarray, np.ndarray]],
    seed: int = SEED,
    n_repeats: int = 10,
) -> dict[str, Any]:
    """Importancia por permutación FUERA de muestra: en cada fold, sobre la validación."""
    per_fold = []
    for tr, va in splits:
        model = clone(build_model(algorithm_id, params, seed)).fit(X.iloc[tr], y.iloc[tr])
        res = permutation_importance(
            model, X.iloc[va], y.iloc[va], scoring="neg_mean_absolute_error",
            n_repeats=n_repeats, random_state=seed,
        )
        per_fold.append(dict(zip(X.columns, res.importances_mean)))
    cols = list(X.columns)
    mean = {c: float(np.mean([f[c] for f in per_fold])) for c in cols}
    std = {c: float(np.std([f[c] for f in per_fold], ddof=1)) for c in cols}
    ranking = sorted(cols, key=lambda c: mean[c], reverse=True)
    return {
        "scoring": "aumento de MAE al permutar (neg_mean_absolute_error)",
        "n_repeats": n_repeats,
        "mean_over_folds": mean,
        "std_over_folds": std,
        "ranking": ranking,
    }


def _segment_bias(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    out = {}
    for name, lo, hi in TARGET_BINS:
        mask = (y >= lo) & (y <= hi)
        n = int(mask.sum())
        out[name] = {
            "n": n,
            "mae": float(np.mean(np.abs(pred[mask] - y[mask]))) if n else None,
            "bias": float(np.mean(pred[mask] - y[mask])) if n else None,
        }
    return out


def run_variant_cv(
    variant: str,
    train_df: pd.DataFrame,
    splits: list[tuple[np.ndarray, np.ndarray]],
    gbr_grid: dict[str, list[Any]],
    seed: int = SEED,
    log=print,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    feats = features_for(variant)
    X, y = train_df[feats], train_df[TARGET_COLUMN]
    res: dict[str, Any] = {"features": feats, "description": VARIANT_DESCRIPTIONS[variant]}
    oofs: dict[str, np.ndarray] = {}

    for algo in ("dummy_median", "linear_regression"):
        cv, oof = cross_validate_model(algo, {}, X, y, splits, seed)
        res[algo] = {"params": {}, "cv": cv}
        oofs[algo] = oof

    grid_results = []
    grid_oofs = []
    for params in ParameterGrid(gbr_grid):
        cv, oof = cross_validate_model("gradient_boosting_regressor", params, X, y, splits, seed)
        grid_results.append({"params": params, "cv": cv})
        grid_oofs.append(oof)
    log(f"  variante {variant}: {len(grid_results)} configuraciones de GBR evaluadas")
    rank = sorted(range(len(grid_results)), key=lambda j: grid_results[j]["cv"]["mean"]["mae"])
    valid = [j for j in rank if not grid_results[j]["cv"]["degenerate"]]
    best_idx = valid[0] if valid else rank[0]
    best_entry = grid_results[best_idx]
    best_by_loss: dict[str, int] = {}
    for j in rank:  # ya ordenado por MAE: la primera aparición de cada loss es la mejor
        best_by_loss.setdefault(grid_results[j]["params"].get("loss", "squared_error"), j)
    res["gradient_boosting_regressor"] = {
        "params": best_entry["params"],
        "cv": best_entry["cv"],
        "selection_rule": "Menor MAE medio en CV entre las configuraciones NO degeneradas. " + DEGENERATE_RULE,
        "all_degenerate": not valid,
        "n_degenerate_configs": len(grid_results) - len(valid),
        "best_overall_including_degenerate": {
            "params": grid_results[rank[0]]["params"], "cv_mean": grid_results[rank[0]]["cv"]["mean"],
            "degenerate": grid_results[rank[0]]["cv"]["degenerate"],
        },
        "grid_rank_by_mae": rank,
        "best_by_loss": {
            loss: {"params": grid_results[j]["params"], "cv_mean": grid_results[j]["cv"]["mean"],
                   "cv_std": grid_results[j]["cv"]["std"], "degenerate": grid_results[j]["cv"]["degenerate"],
                   "n_degenerate_with_this_loss": sum(
                       1 for e in grid_results if e["params"].get("loss", "squared_error") == loss
                       and e["cv"]["degenerate"])}
            for loss, j in best_by_loss.items()
        },
        "grid_results": grid_results,
    }
    oofs["gradient_boosting_regressor"] = grid_oofs[best_idx]
    # Sesgo fuera de fold por tramo del objetivo (solo datos de train, sin test).
    y_arr = y.to_numpy(dtype=float)
    res["oof_bias_by_target_bin"] = {
        algo: _segment_bias(y_arr, clip_predictions(oof)) for algo, oof in oofs.items()
    }
    res["oof_bias_by_target_bin_best_gbr_per_loss"] = {
        loss: _segment_bias(y_arr, clip_predictions(grid_oofs[j])) for loss, j in best_by_loss.items()
    }
    return res, oofs


def best_of_variant(variant_res: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Mejor modelo por MAE en CV (Dummy incluido). En empate exacto gana el más simple."""
    algo = min(ALGORITHMS, key=lambda a: variant_res[a]["cv"]["mean"]["mae"])
    return algo, variant_res[algo]


FEATURE_MODELS = ("linear_regression", "gradient_boosting_regressor")


def best_feature_model(variant_res: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Mejor modelo que USA las features (LR o GBR no degenerado): base de la comparación A/B."""
    algo = min(FEATURE_MODELS, key=lambda a: (variant_res[a]["cv"].get("degenerate", False),
                                               variant_res[a]["cv"]["mean"]["mae"]))
    return algo, variant_res[algo]


# ---------------------------------------------------------------------------
# Comparación A/B
# ---------------------------------------------------------------------------
def paired_comparison(cv_a: dict[str, Any], cv_b: dict[str, Any]) -> dict[str, Any]:
    mae_a = np.array([f["mae"] for f in cv_a["per_fold"]])
    mae_b = np.array([f["mae"] for f in cv_b["per_fold"]])
    diff = mae_a - mae_b  # negativo = A mejor
    return {
        "mae_A_per_fold": mae_a.tolist(),
        "mae_B_per_fold": mae_b.tolist(),
        "diff_A_minus_B_per_fold": diff.tolist(),
        "diff_mean": float(diff.mean()),
        "diff_std": float(diff.std(ddof=1)),
        "folds_A_better": int((diff < 0).sum()),
        "folds_B_better": int((diff > 0).sum()),
        "folds_tied": int((diff == 0).sum()),
    }


def decide_ranking_variant(variants: dict[str, Any]) -> dict[str, Any]:
    per_algo = {
        algo: paired_comparison(variants["A"][algo]["cv"], variants["B"][algo]["cv"]) for algo in ALGORITHMS
    }
    best_a, entry_a = best_feature_model(variants["A"])
    best_b, entry_b = best_feature_model(variants["B"])
    main = paired_comparison(entry_a["cv"], entry_b["cv"])
    gain = -main["diff_mean"]  # mejora media de A sobre B (positivo = A mejor)
    mae_b = entry_b["cv"]["mean"]["mae"]
    rel_gain = gain / mae_b if mae_b else 0.0
    crit_std = gain >= AB_MIN_STD_UNITS * main["diff_std"] and gain > 0
    crit_rel = rel_gain >= AB_MIN_RELATIVE_GAIN
    chosen = "A" if (crit_std and crit_rel) else "B"
    if chosen == "A":
        reason = (f"A mejora a B en {gain:.4f} de MAE ({rel_gain:.2%}), >= 1 desviación estándar entre folds "
                  f"({main['diff_std']:.4f}) y >= 2 %: se usa ranking_percentile.")
    else:
        reason = (f"A no mejora a B de forma clara (mejora media {gain:.4f} de MAE = {rel_gain:.2%}; "
                  f"desviación de las diferencias {main['diff_std']:.4f}; A gana {main['folds_A_better']} de "
                  f"{len(main['diff_A_minus_B_per_fold'])} folds). Se elige B y se excluye ranking_percentile "
                  "para evitar el ciclo ranking -> recompensas -> ranking -> predicción.")
    return {
        "rule": ("Se usa A (con ranking_percentile) solo si la mejora media de MAE de A sobre B, comparando el "
                 "mejor modelo QUE USA LAS FEATURES de cada variante (LR o GBR no degenerado; el Dummy y los GBR "
                 "constantes no usan features y no informan sobre ranking_percentile), con las mismas "
                 "particiones, es >= 1 desviación estándar de las "
                 "diferencias por fold Y >= 2 % del MAE de B. Si no, se elige B."),
        "best_A": {"algorithm_id": best_a, "params": entry_a["params"], "cv_mae_mean": entry_a["cv"]["mean"]["mae"]},
        "best_B": {"algorithm_id": best_b, "params": entry_b["params"], "cv_mae_mean": mae_b},
        "paired_best_models": main,
        "paired_by_algorithm": per_algo,
        "mean_gain_A_over_B": gain,
        "relative_gain_A_over_B": rel_gain,
        "criteria": {"gain_ge_1_std": bool(crit_std), "relative_gain_ge_2pct": bool(crit_rel)},
        "chosen_variant": chosen,
        "uses_ranking_percentile": chosen == "A",
        "reason": reason,
    }


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
@dataclass
class TrainingResult:
    model: Any
    metadata: dict[str, Any]
    report: dict[str, Any]
    splits: list[tuple[np.ndarray, np.ndarray]] = field(repr=False)
    features: list[str] = field(default_factory=list)


def run_training(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    *,
    gbr_grid: dict[str, list[Any]] = GBR_GRID,
    n_splits: int = N_SPLITS,
    seed: int = SEED,
    perm_repeats_cv: int = 10,
    perm_repeats_test: int = 20,
    dataset_paths: tuple[Path, ...] | None = None,
    log=print,
) -> TrainingResult:
    t0 = time.perf_counter()
    splits = make_cv_splits(train_df, n_splits)
    log(f"CV: GroupKFold({n_splits}) por {GROUP_COLUMN}; {len(list(ParameterGrid(gbr_grid)))} configuraciones de GBR")

    variants: dict[str, Any] = {}
    for v in VARIANTS:
        variants[v], _ = run_variant_cv(v, train_df, splits, gbr_grid, seed, log)

    decision = decide_ranking_variant(variants)
    # Control adicional (no decide): mismos hiperparámetros de GBR en A y B, para aislar el efecto
    # de añadir ranking_percentile sin el ruido de la selección de hiperparámetros.
    same = {}
    for ref in VARIANTS:
        params = variants[ref]["gradient_boosting_regressor"]["params"]
        cvs = {v: cross_validate_model("gradient_boosting_regressor", params, train_df[features_for(v)],
                                       train_df[TARGET_COLUMN], splits, seed)[0] for v in VARIANTS}
        same[f"params_best_of_{ref}"] = {"params": params, **paired_comparison(cvs["A"], cvs["B"])}
    decision["gbr_same_hyperparameters_check"] = same
    chosen_variant = decision["chosen_variant"]
    feats = features_for(chosen_variant)
    chosen_algo, chosen_entry = best_of_variant(variants[chosen_variant])
    gbr = variants[chosen_variant]["gradient_boosting_regressor"]
    lr = variants[chosen_variant]["linear_regression"]
    dummy = variants[chosen_variant]["dummy_median"]
    gbr_beats_lr = gbr["cv"]["mean"]["mae"] < lr["cv"]["mean"]["mae"]
    sanity_ok = chosen_entry["cv"]["mean"]["mae"] <= dummy["cv"]["mean"]["mae"]
    _p = paired_comparison(chosen_entry["cv"], dummy["cv"])
    vs_dummy = {
        "mae_diff_chosen_minus_dummy_per_fold": _p["diff_A_minus_B_per_fold"],
        "mean": _p["diff_mean"], "std": _p["diff_std"],
        "folds_chosen_better": _p["folds_A_better"], "folds_dummy_better": _p["folds_B_better"],
        "rmse_chosen_minus_dummy_mean": chosen_entry["cv"]["mean"]["rmse"] - dummy["cv"]["mean"]["rmse"],
    }

    # Importancia por permutación en CV (fuera de muestra) del mejor GBR de cada variante
    # y del modelo elegido si no es GBR. Es descriptiva: no interviene en la selección.
    perm_cv = {}
    for v in VARIANTS:
        X_v = train_df[features_for(v)]
        perm_cv[v] = {"gradient_boosting_regressor": cv_permutation_importance(
            "gradient_boosting_regressor", variants[v]["gradient_boosting_regressor"]["params"],
            X_v, train_df[TARGET_COLUMN], splits, seed, perm_repeats_cv)}
        if chosen_algo == "linear_regression":
            perm_cv[v]["linear_regression"] = cv_permutation_importance(
                "linear_regression", {}, X_v, train_df[TARGET_COLUMN], splits, seed, perm_repeats_cv)

    # Refit sobre TODO train.
    model = build_model(chosen_algo, chosen_entry["params"], seed)
    model.fit(train_df[feats], train_df[TARGET_COLUMN])
    train_seconds = time.perf_counter() - t0
    log(f"Elegido: {chosen_algo} (variante {chosen_variant}); entrenamiento {train_seconds:.1f} s")

    candidates = {
        v: {a: variants[v][a]["params"] for a in ALGORITHMS} for v in VARIANTS
    }
    t1 = time.perf_counter()
    test_eval = ev.evaluate_test(
        model=model, algorithm_id=chosen_algo, features=feats, variant=chosen_variant,
        train_df=train_df, test_df=test_df, candidates=candidates, seed=seed, perm_repeats=perm_repeats_test,
    )
    eval_seconds = time.perf_counter() - t1

    cv_main = chosen_entry["cv"]
    excluded = dict(EXCLUDED_COLUMNS)
    excluded["next_mission_attempts"] = "Objetivo del modelo."
    if chosen_variant == "B":
        excluded[RANKING_FEATURE] = RANKING_EXCLUSION_REASON
    ranking_decision_meta = {k: decision[k] for k in (
        "rule", "chosen_variant", "uses_ranking_percentile", "reason", "mean_gain_A_over_B",
        "relative_gain_A_over_B", "criteria")}
    ranking_decision_meta["paired_best_models"] = decision["paired_best_models"]

    metrics = {
        "selection_metric": "mae",
        "cv": {"mean": cv_main["mean"], "std": cv_main["std"], "n_splits": n_splits},
        "cv_baseline_dummy_median": {"mean": dummy["cv"]["mean"], "std": dummy["cv"]["std"]},
        "test_raw": test_eval["chosen"]["metrics"]["raw"],
        "test_clipped": test_eval["chosen"]["metrics"]["clipped"],
        "test_baseline_dummy_median": test_eval["comparison"][chosen_variant]["dummy_median"]["clipped"],
    }
    limitations = build_limitations(train_df, test_df)
    paths = dataset_paths or (ADAPTIVE_RAW, ADAPTIVE_PROCESSED_DIR / "train.csv", ADAPTIVE_PROCESSED_DIR / "test.csv")
    metadata = {
        "name": MODEL_NAME,
        "version": MODEL_VERSION,
        "algorithm": ALGORITHMS[chosen_algo],
        "algorithm_id": chosen_algo,
        "hyperparameters": {**chosen_entry["params"], **({"random_state": seed}
                                                         if chosen_algo == "gradient_boosting_regressor" else {})},
        "features": feats,
        "all_input_features": list(FEATURE_COLUMNS),
        "excluded_features": excluded,
        "target": TARGET_COLUMN,
        "target_range": [TARGET_MIN, TARGET_MAX],
        "target_censoring": "El objetivo está censurado en 10: un 10 significa '10 o más intentos'.",
        "prediction_clipping": {"min": TARGET_MIN, "max": TARGET_MAX},
        "ranking_percentile_decision": ranking_decision_meta,
        "trained_on_synthetic_data": True,
        "trained_at": utc_now_iso(),
        "seed": seed,
        "dependencies": dependency_versions(),
        "datasets": dataset_fingerprint(*paths),
        "metrics": metrics,
        "data_provenance": {
            "source": "Simulación de machine_learning/adaptive_model/generate_dataset.py (seed 42, 80 estudiantes).",
            "synthetic": True,
            "split": "group_split por student_id (≈80/20 de estudiantes, seed 42).",
            "train_rows": len(train_df), "train_students": int(train_df[GROUP_COLUMN].nunique()),
            "test_rows": len(test_df), "test_students": int(test_df[GROUP_COLUMN].nunique()),
        },
        "limitations": limitations,
    }

    n_grid = len(list(ParameterGrid(gbr_grid)))
    report = {
        "summary": {
            "chosen_model": {
                "algorithm": ALGORITHMS[chosen_algo], "algorithm_id": chosen_algo,
                "hyperparameters": chosen_entry["params"], "variant": chosen_variant,
                "features": feats, "version": MODEL_VERSION,
            },
            "selection_metric": "MAE (GroupKFold 5 por student_id sobre train)",
            "cv_mae": {"mean": cv_main["mean"]["mae"], "std": cv_main["std"]["mae"]},
            "cv_rmse": {"mean": cv_main["mean"]["rmse"], "std": cv_main["std"]["rmse"]},
            "cv_r2": {"mean": cv_main["mean"]["r2"], "std": cv_main["std"]["r2"]},
            "cv_medae": {"mean": cv_main["mean"]["medae"], "std": cv_main["std"]["medae"]},
            "test_raw": metrics["test_raw"],
            "test_clipped": metrics["test_clipped"],
            "baseline": {
                "algorithm_id": "dummy_median",
                "cv_mae": {"mean": dummy["cv"]["mean"]["mae"], "std": dummy["cv"]["std"]["mae"]},
                "test_clipped": metrics["test_baseline_dummy_median"],
            },
            "linear_regression_cv_mae": {"mean": lr["cv"]["mean"]["mae"], "std": lr["cv"]["std"]["mae"]},
            "gbr_cv_mae": {"mean": gbr["cv"]["mean"]["mae"], "std": gbr["cv"]["std"]["mae"]},
            "gbr_beats_linear_regression_cv": bool(gbr_beats_lr),
            "sanity_chosen_cv_mae_le_dummy": bool(sanity_ok),
            "chosen_vs_dummy_cv": vs_dummy,
            "ranking_percentile_decision": {
                "chosen_variant": chosen_variant, "uses_ranking_percentile": chosen_variant == "A",
                "reason": decision["reason"],
            },
            "high_tail_underestimation": test_eval["underestimation"]["verdict"],
            "trained_on_synthetic_data": True,
        },
        "data": metadata["data_provenance"] | {"datasets": metadata["datasets"]},
        "config": {
            "seed": seed,
            "cv": f"GroupKFold(n_splits={n_splits}) por {GROUP_COLUMN}, mismas particiones para todo",
            "selection_metric": "mae (neg_mean_absolute_error)",
            "std_ddof": 1,
            "gbr_grid": gbr_grid,
            "gbr_grid_size": n_grid,
            "total_cv_fits": (n_grid + 2) * len(VARIANTS) * n_splits,
            "ab_rule": {"min_std_units": AB_MIN_STD_UNITS, "min_relative_gain": AB_MIN_RELATIVE_GAIN},
            "absolute_error_note": (
                "loss='absolute_error' estima la mediana condicional. Con un objetivo muy asimétrico "
                "(mediana 1, media ~2.1) tiende a predecir valores bajos y a subestimar la cola alta (6-10), "
                "aunque minimice el MAE. Ver oof_bias_by_target_bin_best_gbr_per_loss y test.segments."
            ),
            "degenerate_rule": DEGENERATE_RULE,
            "degenerate_configs_by_variant": {
                v: {loss: e["n_degenerate_with_this_loss"]
                    for loss, e in variants[v]["gradient_boosting_regressor"]["best_by_loss"].items()}
                for v in VARIANTS
            },
        },
        "cv": {"splits": describe_splits(train_df, splits), "variants": variants,
               "permutation_importance_cv": perm_cv},
        "ranking_percentile_comparison": decision,
        "selection": {
            "chosen_variant": chosen_variant,
            "chosen_algorithm_id": chosen_algo,
            "chosen_params": chosen_entry["params"],
            "cv_mae_by_algorithm": {a: variants[chosen_variant][a]["cv"]["mean"]["mae"] for a in ALGORITHMS},
            "gbr_beats_linear_regression_cv": bool(gbr_beats_lr),
            "sanity_chosen_cv_mae_le_dummy": bool(sanity_ok),
            "candidates": candidates,
            "justification": (
                "Se elige el modelo con menor MAE medio en CV dentro de la variante decidida por la regla A/B."
                + ("" if gbr_beats_lr else " GBR NO supera a LinearRegression en CV: se elige el de menor MAE.")
            ),
        },
        "test": test_eval,
        "timing_seconds": {"training_cv_and_refit": train_seconds, "test_evaluation": eval_seconds},
        "limitations": limitations,
    }
    return TrainingResult(model=model, metadata=metadata, report=report, splits=splits, features=feats)


def save_outputs(
    result: TrainingResult,
    model_path: Path = ADAPTIVE_MODEL_FILE,
    metadata_path: Path = ADAPTIVE_METADATA_FILE,
    report_base: Path = ADAPTIVE_TRAINING_REPORT,
) -> dict[str, Any]:
    full_meta = save_artifact(result.model, model_path, result.metadata, metadata_path)
    result.report["summary"]["artifact"] = full_meta["artifact"]
    rp.write_report(result.report, report_base)
    return full_meta


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Entrena el motor adaptativo (datos SINTÉTICOS).")
    parser.add_argument("--processed-dir", type=Path, default=ADAPTIVE_PROCESSED_DIR)
    parser.add_argument("--quick", action="store_true", help="Grid mínimo (solo para pruebas).")
    parser.add_argument("--model-path", type=Path, default=ADAPTIVE_MODEL_FILE)
    parser.add_argument("--metadata-path", type=Path, default=ADAPTIVE_METADATA_FILE)
    parser.add_argument("--report-base", type=Path, default=ADAPTIVE_TRAINING_REPORT)
    args = parser.parse_args(argv)

    t0 = time.perf_counter()
    train_df, test_df = load_split(args.processed_dir)
    result = run_training(
        train_df, test_df, gbr_grid=QUICK_GBR_GRID if args.quick else GBR_GRID,
        dataset_paths=(ADAPTIVE_RAW, args.processed_dir / "train.csv", args.processed_dir / "test.csv"),
    )
    meta = save_outputs(result, args.model_path, args.metadata_path, args.report_base)
    s = result.report["summary"]
    print(f"Modelo: {s['chosen_model']['algorithm_id']} variante {s['chosen_model']['variant']} "
          f"{s['chosen_model']['hyperparameters']}")
    print(f"CV MAE {s['cv_mae']['mean']:.4f} +/- {s['cv_mae']['std']:.4f} | Dummy "
          f"{s['baseline']['cv_mae']['mean']:.4f} +/- {s['baseline']['cv_mae']['std']:.4f}")
    print(f"Test MAE crudo {s['test_raw']['mae']:.4f} | recortado {s['test_clipped']['mae']:.4f}")
    print(f"Artefacto sha256 {meta['artifact']['sha256'][:12]}... | tiempo total {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    main()
