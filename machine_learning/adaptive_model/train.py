"""Entrenamiento del motor adaptativo, versión 2.0.0 (Fase 3.1).

Flujo (``docs/CONTRACT_PHASE3_1.md`` §3):

1. Particiones ``GroupKFold(n_splits=5)`` por ``student_id`` calculadas UNA vez sobre
   train y compartidas por todos los candidatos.
2. CV de los baselines (``DummyRegressor`` mediana y media, ``LinearRegression``) y de
   ``GradientBoostingRegressor`` con ``loss`` ∈ {squared_error, huber} × esquema de
   pesos (uniforme y ponderación moderada de y ≥ 6) × grid de hiperparámetros.
   Los pesos se pasan SOLO a ``fit`` (``sample_weight``); toda métrica es SIN ponderar
   y sobre la predicción recortada a [1, 10] (la que devuelve la API).
3. Selección (regla del contrato): la menor RMSE de CV, siempre que el candidato no
   empeore el MAE global de CV más de un 5 % ni el MAE del segmento 1–2 (fuera de fold)
   más de un 25 % frente al mejor GBR uniforme (menor RMSE de CV entre los uniformes).
4. Refit del elegido sobre todo train y evaluación ÚNICA sobre test.
5. Artefacto en ``trained_models/versions/adaptive/<version>/`` y reporte en
   ``reports/versions/adaptive/<version>/``. NUNCA escribe en la raíz ni promueve.

Features: las 7 de la v1 (``ranking_percentile`` sigue excluida).

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.train [--version 2.0.0] [--quick]
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.base import clone
from sklearn.model_selection import GroupKFold, ParameterGrid

from machine_learning.adaptive_model import evaluate as ev
from machine_learning.adaptive_model import report as rp
from machine_learning.adaptive_model.models import (
    ALGORITHMS,
    BASELINES_V2,
    GBR_GRID_V2,
    GBR_LOSSES_V2,
    GROUP_COLUMN,
    MODEL_NAME,
    MODEL_VERSION,
    QUICK_GBR_GRID_V2,
    RANKING_FEATURE,
    SEED,
    TARGET_MAX,
    TARGET_MIN,
    V2_FEATURES,
    WEIGHT_SCHEMES,
    assert_safe_features,
    build_model,
    clip_predictions,
    regression_metrics,
    sample_weights,
)
from machine_learning.adaptive_model.preprocessing import EXCLUDED_COLUMNS, FEATURE_COLUMNS, TARGET_COLUMN
from machine_learning.common.artifacts import (
    dataset_fingerprint,
    dependency_versions,
    save_artifact,
    utc_now_iso,
)
from machine_learning.common.model_versions import model_paths
from machine_learning.common.paths import ADAPTIVE_PROCESSED_DIR, ADAPTIVE_RAW

N_SPLITS = 5
CV_METRICS = ("rmse", "mae", "r2", "medae", "bias")
MAX_MAE_INCREASE = 0.05  # vs mejor GBR uniforme
MAX_SEG12_MAE_INCREASE = 0.25  # vs mejor GBR uniforme
SELECTION_RULE = (
    "Se elige el candidato (LinearRegression o cualquier GBR, con o sin pesos) con la MENOR RMSE media de CV "
    "(GroupKFold 5 por student_id, predicción recortada a [1, 10], sin ponderar), siempre que: (a) su MAE medio "
    "de CV no supere en más de un 5 % al del mejor GBR uniforme, y (b) su MAE fuera de fold en el segmento 1-2 no "
    "supere en más de un 25 % al del mejor GBR uniforme. 'Mejor GBR uniforme' = GBR sin pesos con menor RMSE de "
    "CV (cualquier loss). Los Dummy son baselines y no son candidatos. En empate gana el primero en el orden "
    "del grid (determinista)."
)
RANKING_EXCLUSION_REASON = (
    "Excluida desde la v1 (no mejoraba el MAE en CV) y por contrato en la v2: evita el ciclo ranking -> "
    "recompensas -> ranking -> predicción."
)


# ---------------------------------------------------------------------------
# Datos y particiones
# ---------------------------------------------------------------------------
def load_split(processed_dir: Path = ADAPTIVE_PROCESSED_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_csv(processed_dir / "train.csv"), pd.read_csv(processed_dir / "test.csv")


def make_cv_splits(train_df: pd.DataFrame, n_splits: int = N_SPLITS) -> list[tuple[np.ndarray, np.ndarray]]:
    """Particiones por estudiante. Se calculan una vez y se reutilizan en todo el CV."""
    return list(GroupKFold(n_splits=n_splits).split(train_df, train_df[TARGET_COLUMN], groups=train_df[GROUP_COLUMN]))


def describe_splits(train_df: pd.DataFrame, splits: list[tuple[np.ndarray, np.ndarray]]) -> list[dict[str, Any]]:
    out = []
    for i, (tr, va) in enumerate(splits):
        s_tr, s_va = set(train_df[GROUP_COLUMN].iloc[tr]), set(train_df[GROUP_COLUMN].iloc[va])
        y_va = train_df[TARGET_COLUMN].iloc[va]
        out.append({
            "fold": i, "n_train_rows": len(tr), "n_val_rows": len(va),
            "n_train_students": len(s_tr), "n_val_students": len(s_va),
            "shared_students": len(s_tr & s_va), "val_rows_target_ge_6": int((y_va >= 6).sum()),
        })
    return out


# ---------------------------------------------------------------------------
# Candidatos
# ---------------------------------------------------------------------------
def candidate_list(gbr_grid: dict[str, list[Any]]) -> list[dict[str, Any]]:
    """Lista determinista de candidatos: baselines y GBR (loss × pesos × grid)."""
    cands: list[dict[str, Any]] = [
        {"name": b, "algorithm_id": b, "params": {}, "weights": "uniform", "kind": "baseline"} for b in BASELINES_V2
    ]
    for loss in GBR_LOSSES_V2:
        for scheme in WEIGHT_SCHEMES:
            for i, params in enumerate(ParameterGrid(gbr_grid)):
                full = {**params, "loss": loss}
                cands.append({
                    "name": f"gbr_{loss}_{scheme}_{i:02d}", "algorithm_id": "gradient_boosting_regressor",
                    "params": full, "weights": scheme, "kind": "gbr",
                })
    return cands


def fit_model(entry: dict[str, Any], X: pd.DataFrame, y: pd.Series, seed: int = SEED) -> Any:
    """Ajusta un candidato. Los pesos SOLO se pasan a ``fit``."""
    model = clone(build_model(entry["algorithm_id"], entry["params"], seed))
    w = sample_weights(y, entry["weights"])
    return model.fit(X, y) if w is None else model.fit(X, y, sample_weight=w)


def cross_validate_candidate(
    entry: dict[str, Any],
    X: pd.DataFrame,
    y: pd.Series,
    splits: list[tuple[np.ndarray, np.ndarray]],
    seed: int = SEED,
) -> tuple[dict[str, Any], np.ndarray]:
    """CV con particiones fijas. Métricas SIN ponderar sobre la predicción recortada."""
    oof = np.full(len(y), np.nan)
    per_fold = []
    for tr, va in splits:
        model = fit_model(entry, X.iloc[tr], y.iloc[tr], seed)
        pred = clip_predictions(model.predict(X.iloc[va]))
        oof[va] = pred
        per_fold.append(regression_metrics(y.iloc[va], pred))
    mean = {m: float(np.mean([f[m] for f in per_fold])) for m in CV_METRICS}
    std = {m: float(np.std([f[m] for f in per_fold], ddof=1)) for m in CV_METRICS}
    return {"per_fold": per_fold, "mean": mean, "std": std}, oof


def run_cv(
    candidates: list[dict[str, Any]],
    X: pd.DataFrame,
    y: pd.Series,
    splits: list[tuple[np.ndarray, np.ndarray]],
    seed: int = SEED,
    n_jobs: int = 1,
) -> list[dict[str, Any]]:
    """CV de todos los candidatos (paralelo y determinista). Añade ``cv``, ``oof`` y ``segments_oof``."""
    results = Parallel(n_jobs=n_jobs)(delayed(cross_validate_candidate)(c, X, y, splits, seed) for c in candidates)
    out = []
    for c, (cv, oof) in zip(candidates, results):
        out.append({**c, "cv": cv, "oof": oof, "segments_oof": ev.segment_metrics(y, oof)})
    return out


# ---------------------------------------------------------------------------
# Selección
# ---------------------------------------------------------------------------
def select(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aplica la regla de selección del contrato §3. Devuelve el elegido y la traza."""
    gbr_uniform = [r for r in results if r["kind"] == "gbr" and r["weights"] == "uniform"]
    if not gbr_uniform:
        raise ValueError("No hay GBR uniformes: la regla de selección necesita una referencia.")
    ref = min(gbr_uniform, key=lambda r: r["cv"]["mean"]["rmse"])
    ref_mae = ref["cv"]["mean"]["mae"]
    ref_seg12 = ref["segments_oof"]["1-2"]["mae"]
    trace = []
    for r in results:
        if r["kind"] == "baseline" and r["algorithm_id"] != "linear_regression":
            continue
        mae_ok = r["cv"]["mean"]["mae"] <= ref_mae * (1 + MAX_MAE_INCREASE)
        seg12 = r["segments_oof"]["1-2"]["mae"]
        seg_ok = seg12 is not None and ref_seg12 is not None and seg12 <= ref_seg12 * (1 + MAX_SEG12_MAE_INCREASE)
        trace.append({"name": r["name"], "rmse": r["cv"]["mean"]["rmse"], "mae": r["cv"]["mean"]["mae"],
                      "seg12_mae": seg12, "mae_ok": bool(mae_ok), "seg12_ok": bool(seg_ok),
                      "eligible": bool(mae_ok and seg_ok)})
    eligible = [t for t in trace if t["eligible"]]
    best_name = min(eligible, key=lambda t: t["rmse"])["name"]  # min estable: primero en orden de grid
    best_unrestricted = min(trace, key=lambda t: t["rmse"])
    by_name = {r["name"]: r for r in results}
    return {
        "rule": SELECTION_RULE,
        "reference_best_uniform_gbr": ref["name"],
        "reference_cv_mae": ref_mae,
        "reference_seg12_mae": ref_seg12,
        "thresholds": {"max_cv_mae": ref_mae * (1 + MAX_MAE_INCREASE),
                       "max_seg12_mae": ref_seg12 * (1 + MAX_SEG12_MAE_INCREASE)},
        "n_candidates": len(trace),
        "n_eligible": len(eligible),
        "chosen": best_name,
        "chosen_entry": by_name[best_name],
        "reference_entry": ref,
        "best_rmse_ignoring_constraints": best_unrestricted,
        "constraints_changed_choice": best_unrestricted["name"] != best_name,
        "trace": trace,
    }


def best_by_loss_and_weights(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Mejor configuración (menor RMSE de CV) de cada combinación loss × pesos."""
    out: dict[str, dict[str, Any]] = {}
    for r in results:
        if r["kind"] != "gbr":
            continue
        key = f"{r['params']['loss']} / {r['weights']}"
        if key not in out or r["cv"]["mean"]["rmse"] < out[key]["cv"]["mean"]["rmse"]:
            out[key] = r
    return out


def cv_permutation_importance(
    entry: dict[str, Any], X: pd.DataFrame, y: pd.Series, splits, seed: int = SEED, n_repeats: int = 10
) -> dict[str, Any]:
    """Importancia por permutación FUERA de muestra: en cada fold, sobre la validación (aumento de RMSE)."""
    per_fold = []
    for tr, va in splits:
        model = fit_model(entry, X.iloc[tr], y.iloc[tr], seed)
        res = ev.permutation_importances(model, X.iloc[va], y.iloc[va], seed, n_repeats)
        per_fold.append(res["mean"])
    cols = list(X.columns)
    mean = {c: float(np.mean([f[c] for f in per_fold])) for c in cols}
    std = {c: float(np.std([f[c] for f in per_fold], ddof=1)) for c in cols}
    return {
        "scoring": "aumento de RMSE (predicción recortada) al permutar, fuera de fold",
        "n_repeats": n_repeats, "mean_over_folds": mean, "std_over_folds": std,
        "ranking": sorted(cols, key=lambda c: mean[c], reverse=True),
    }


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    """Candidato sin las predicciones fuera de fold (para JSON)."""
    return {k: v for k, v in entry.items() if k != "oof"}


def _candidate_spec(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: entry[k] for k in ("name", "algorithm_id", "params", "weights")}


def build_limitations(train_df: pd.DataFrame, test_df: pd.DataFrame) -> list[str]:
    n_tr = int((train_df[TARGET_COLUMN] >= 6).sum())
    n_te = int((test_df[TARGET_COLUMN] >= 6).sum())
    return [
        "Datos SINTÉTICOS (generador v2): el modelo se entrenó y evaluó con una simulación, no con estudiantes "
        "reales; las métricas dependen de los supuestos del generador.",
        "El objetivo está censurado en 10: un 10 significa '10 o más intentos'.",
        "Hay ruido irreducible: incluso el predictor oráculo con el estado latente completo subestima en media el "
        "segmento 6-10 (ver el reporte del dataset v2).",
        "No hay validación con estudiantes reales; las métricas pueden no trasladarse a producción.",
        "La predicción de intentos no implica ninguna recompensa: la política de recompensas es un servicio "
        "posterior e independiente.",
        f"La cola alta (6-10 intentos) sigue siendo minoritaria ({n_tr} filas en train, {n_te} en test).",
    ]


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
    version: str = MODEL_VERSION,
    gbr_grid: dict[str, list[Any]] = GBR_GRID_V2,
    n_splits: int = N_SPLITS,
    seed: int = SEED,
    perm_repeats_cv: int = 10,
    perm_repeats_test: int = 20,
    dataset_paths: tuple[Path, ...] | None = None,
    n_jobs: int = 1,
    log=print,
) -> TrainingResult:
    t0 = time.perf_counter()
    feats = list(V2_FEATURES)
    assert_safe_features(feats)
    X, y = train_df[feats], train_df[TARGET_COLUMN]
    splits = make_cv_splits(train_df, n_splits)
    candidates = candidate_list(gbr_grid)
    n_gbr = sum(c["kind"] == "gbr" for c in candidates)
    log(f"CV: GroupKFold({n_splits}) por {GROUP_COLUMN}; {len(candidates)} candidatos ({n_gbr} GBR)")

    results = run_cv(candidates, X, y, splits, seed, n_jobs)
    cv_seconds = time.perf_counter() - t0
    sel = select(results)
    chosen = sel["chosen_entry"]
    ref = sel["reference_entry"]
    log(f"Elegido: {chosen['name']} {chosen['params']} pesos={chosen['weights']} "
        f"(CV RMSE {chosen['cv']['mean']['rmse']:.4f}); CV {cv_seconds:.1f} s")

    baselines = {r["name"]: r for r in results if r["kind"] == "baseline"}
    best_combo = best_by_loss_and_weights(results)
    beats_all_baselines = all(chosen["cv"]["mean"]["rmse"] < b["cv"]["mean"]["rmse"] for b in baselines.values())

    t_perm = time.perf_counter()
    perm_cv = cv_permutation_importance(chosen, X, y, splits, seed, perm_repeats_cv)
    perm_seconds = time.perf_counter() - t_perm

    model = fit_model(chosen, X, y, seed)  # refit sobre TODO train
    references = {name: _candidate_spec(b) for name, b in baselines.items()}
    references["best_uniform_gbr"] = _candidate_spec(ref)

    t1 = time.perf_counter()
    test_eval = ev.evaluate_test(model=model, features=feats, train_df=train_df, test_df=test_df,
                                 references=references, seed=seed, perm_repeats=perm_repeats_test)
    eval_seconds = time.perf_counter() - t1
    total_seconds = time.perf_counter() - t0

    excluded = dict(EXCLUDED_COLUMNS)
    excluded[TARGET_COLUMN] = "Objetivo del modelo."
    excluded[RANKING_FEATURE] = RANKING_EXCLUSION_REASON
    weighting = {
        "scheme": chosen["weights"],
        "description": WEIGHT_SCHEMES[chosen["weights"]],
        "applied": "solo en fit (sample_weight); la evaluación y la selección NO se ponderan",
        "schemes_evaluated": WEIGHT_SCHEMES,
    }
    cv_main = chosen["cv"]
    summary_cv = {m: {"mean": cv_main["mean"][m], "std": cv_main["std"][m]} for m in CV_METRICS}
    metrics = {
        "selection_metric": "rmse",
        "cv": {"mean": cv_main["mean"], "std": cv_main["std"], "n_splits": n_splits},
        "cv_segments_oof": chosen["segments_oof"],
        "cv_baselines": {n: {"mean": b["cv"]["mean"], "std": b["cv"]["std"]} for n, b in baselines.items()},
        "test_clipped": test_eval["chosen"]["metrics"]["clipped"],
        "test_raw": test_eval["chosen"]["metrics"]["raw"],
        "test_segments": test_eval["chosen"]["segments"],
    }
    paths = dataset_paths or (ADAPTIVE_RAW, ADAPTIVE_PROCESSED_DIR / "train.csv", ADAPTIVE_PROCESSED_DIR / "test.csv")
    limitations = build_limitations(train_df, test_df)
    provenance = {
        "source": "Simulación de machine_learning/adaptive_model/generate_dataset.py (generador v2, seed 42).",
        "synthetic": True,
        "split": "group_split por student_id (≈80/20 de estudiantes, seed 42).",
        "train_rows": len(train_df), "train_students": int(train_df[GROUP_COLUMN].nunique()),
        "test_rows": len(test_df), "test_students": int(test_df[GROUP_COLUMN].nunique()),
    }
    hyper = dict(chosen["params"])
    if chosen["algorithm_id"] == "gradient_boosting_regressor":
        hyper["random_state"] = seed
    metadata = {
        "name": MODEL_NAME,
        "version": version,
        "algorithm": ALGORITHMS[chosen["algorithm_id"]],
        "algorithm_id": chosen["algorithm_id"],
        "hyperparameters": hyper,
        "features": feats,
        "all_input_features": list(FEATURE_COLUMNS),
        "excluded_features": excluded,
        "target": TARGET_COLUMN,
        "target_range": [TARGET_MIN, TARGET_MAX],
        "target_censoring": "El objetivo está censurado en 10: un 10 significa '10 o más intentos'.",
        "prediction_clipping": {"min": TARGET_MIN, "max": TARGET_MAX},
        "sample_weighting": weighting,
        "selection_rule": SELECTION_RULE,
        "trained_on_synthetic_data": True,
        "is_synthetic": True,
        "trained_at": utc_now_iso(),
        "seed": seed,
        "dependencies": dependency_versions(),
        "datasets": dataset_fingerprint(*paths),
        "metrics": metrics,
        "data_provenance": provenance,
        "limitations": limitations,
    }

    report = {
        "schema": ev.REPORT_SCHEMA,
        "summary": {
            "version": version,
            "chosen_model": {
                "name": chosen["name"], "algorithm": ALGORITHMS[chosen["algorithm_id"]],
                "algorithm_id": chosen["algorithm_id"], "hyperparameters": hyper, "weights": chosen["weights"],
                "features": feats,
            },
            "selection_metric": "RMSE (GroupKFold 5 por student_id sobre train; predicción recortada, sin ponderar)",
            "cv": summary_cv,
            "cv_segments_oof": chosen["segments_oof"],
            "baselines_cv": {n: {m: {"mean": b["cv"]["mean"][m], "std": b["cv"]["std"][m]} for m in ("rmse", "mae", "r2")}
                             for n, b in baselines.items()},
            "beats_all_baselines_cv_rmse": bool(beats_all_baselines),
            "reference_best_uniform_gbr": {
                "name": ref["name"], "params": ref["params"],
                "cv": {m: {"mean": ref["cv"]["mean"][m], "std": ref["cv"]["std"][m]} for m in ("rmse", "mae", "r2")},
                "segments_oof": ref["segments_oof"],
            },
            "test_clipped": metrics["test_clipped"],
            "test_raw": metrics["test_raw"],
            "test_segments": metrics["test_segments"],
            "high_tail_underestimation_test": test_eval["underestimation_verdict"],
            "sample_weighting": weighting,
            "selection_rule": SELECTION_RULE,
            "trained_on_synthetic_data": True,
        },
        "data": provenance | {"datasets": metadata["datasets"]},
        "config": {
            "seed": seed,
            "cv": f"GroupKFold(n_splits={n_splits}) por {GROUP_COLUMN}, mismas particiones para todo",
            "features": feats,
            "gbr_losses": list(GBR_LOSSES_V2),
            "gbr_grid": gbr_grid,
            "gbr_grid_size_per_loss_and_scheme": len(list(ParameterGrid(gbr_grid))),
            "weight_schemes": WEIGHT_SCHEMES,
            "n_candidates": len(candidates),
            "n_gbr_candidates": n_gbr,
            "total_cv_fits": len(candidates) * n_splits,
            "evaluation": "Todas las métricas sobre predicción recortada a [1, 10], sin ponderar.",
            "std_ddof": 1,
        },
        "cv": {
            "splits": describe_splits(train_df, splits),
            "baselines": {n: _public(b) for n, b in baselines.items()},
            "best_by_loss_and_weights": {k: _public(v) for k, v in best_combo.items()},
            "all_candidates": [
                {"name": r["name"], "algorithm_id": r["algorithm_id"], "params": r["params"], "weights": r["weights"],
                 "cv_mean": r["cv"]["mean"], "cv_std": r["cv"]["std"],
                 "seg_6_10_bias": r["segments_oof"]["6-10"]["bias"], "seg_1_2_mae": r["segments_oof"]["1-2"]["mae"]}
                for r in results
            ],
            "permutation_importance_cv": perm_cv,
        },
        "selection": {
            **{k: v for k, v in sel.items() if k not in ("chosen_entry", "reference_entry")},
            "chosen_candidate": _candidate_spec(chosen),
            "test_references": references,
        },
        "test": test_eval,
        "timing_seconds": {"cv": cv_seconds, "permutation_cv": perm_seconds, "test_evaluation": eval_seconds,
                           "total": total_seconds, "n_jobs": n_jobs},
        "limitations": limitations,
    }
    return TrainingResult(model=model, metadata=metadata, report=report, splits=splits, features=feats)


def save_outputs(
    result: TrainingResult,
    model_path: Path | None = None,
    metadata_path: Path | None = None,
    report_base: Path | None = None,
) -> dict[str, Any]:
    """Guarda el artefacto (con SHA-256) y el reporte. Por defecto, en la carpeta de la versión."""
    version = result.metadata["version"]
    default_model, default_meta = model_paths("adaptive", version)
    full_meta = save_artifact(result.model, model_path or default_model, result.metadata,
                              metadata_path or default_meta)
    result.report["summary"]["artifact"] = full_meta["artifact"]
    rp.write_report(result.report, report_base or ev.training_report_base(version))
    return full_meta


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Entrena el motor adaptativo v2 (datos SINTÉTICOS).")
    parser.add_argument("--version", default=MODEL_VERSION)
    parser.add_argument("--processed-dir", type=Path, default=ADAPTIVE_PROCESSED_DIR)
    parser.add_argument("--raw", type=Path, default=ADAPTIVE_RAW)
    parser.add_argument("--quick", action="store_true", help="Grid mínimo (solo para pruebas).")
    parser.add_argument("--n-jobs", type=int, default=-1)
    args = parser.parse_args(argv)
    if args.version == "1.0.0":
        raise SystemExit("La versión 1.0.0 está congelada: no se reentrena.")

    t0 = time.perf_counter()
    train_df, test_df = load_split(args.processed_dir)
    result = run_training(
        train_df, test_df, version=args.version, gbr_grid=QUICK_GBR_GRID_V2 if args.quick else GBR_GRID_V2,
        dataset_paths=(args.raw, args.processed_dir / "train.csv", args.processed_dir / "test.csv"),
        n_jobs=args.n_jobs,
    )
    meta = save_outputs(result)
    s = result.report["summary"]
    print(f"Modelo: {s['chosen_model']['name']} {s['chosen_model']['hyperparameters']} pesos={s['chosen_model']['weights']}")
    print(f"CV RMSE {s['cv']['rmse']['mean']:.4f} +/- {s['cv']['rmse']['std']:.4f} | MAE {s['cv']['mae']['mean']:.4f} "
          f"| R2 {s['cv']['r2']['mean']:.4f}")
    for n, b in s["baselines_cv"].items():
        print(f"  baseline {n}: RMSE {b['rmse']['mean']:.4f} MAE {b['mae']['mean']:.4f} R2 {b['r2']['mean']:.4f}")
    print(f"Test (recortado) RMSE {s['test_clipped']['rmse']:.4f} MAE {s['test_clipped']['mae']:.4f} "
          f"R2 {s['test_clipped']['r2']:.4f}")
    print(f"Artefacto sha256 {meta['artifact']['sha256'][:12]}... | tiempo total {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    main()
