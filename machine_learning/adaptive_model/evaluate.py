"""Evaluación final del motor adaptativo sobre TEST (Fase 3.1, versión 2.0.0).

El test solo se usa aquí, después de la selección: nada de lo que se calcula en este
módulo interviene en la elección de modelo, pesos ni hiperparámetros. Las
importancias sobre test son descriptivas. La evaluación NUNCA se pondera.

Convención de signo: ``error = predicho − real``. Un sesgo NEGATIVO significa que el
modelo SUBESTIMA los intentos.

Uso independiente (requiere haber ejecutado ``train`` antes)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.evaluate --version 2.0.0

Carga el artefacto de ``trained_models/versions/adaptive/<version>/`` con verificación
de hash, comprueba que los datasets coinciden con los de los metadatos, recalcula la
evaluación y actualiza la sección ``test`` de
``reports/versions/adaptive/<version>/adaptive_training_report.{json,md}``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from machine_learning.adaptive_model import report as rp
from machine_learning.adaptive_model.models import (
    GROUP_COLUMN,
    MODEL_VERSION,
    PROFILE_COLUMN,
    SEED,
    build_model,
    clip_predictions,
    raw_and_clipped_metrics,
    regression_metrics,
    sample_weights,
)
from machine_learning.adaptive_model.preprocessing import TARGET_COLUMN
from machine_learning.common.artifacts import dataset_fingerprint
from machine_learning.common.model_versions import model_paths, report_dir
from machine_learning.common.paths import ADAPTIVE_PROCESSED_DIR, ADAPTIVE_RAW

TARGET_BINS: list[tuple[str, int, int]] = [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10)]
RESIDUAL_BIN_EDGES = [-np.inf, -5, -3, -2, -1, -0.5, 0.5, 1, 2, 3, 5, np.inf]
PERCENTILES = [1, 5, 10, 25, 50, 75, 90, 95, 99]
REPORT_SCHEMA = "adaptive_training_report/v2"
TRAINING_REPORT_NAME = "adaptive_training_report"


def training_report_base(version: str) -> Path:
    return report_dir("adaptive", version) / TRAINING_REPORT_NAME


# ---------------------------------------------------------------------------
# Métricas por segmento del objetivo (CV, test y comparación usan esta función)
# ---------------------------------------------------------------------------
def segment_metrics(y_true: Any, y_pred: Any) -> dict[str, dict[str, Any]]:
    """Por segmento (1-2, 3-5, 6-10): n, MAE, RMSE, sesgo, % subestimado, media real y predicha."""
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    out: dict[str, dict[str, Any]] = {}
    for name, lo, hi in TARGET_BINS:
        m = (y >= lo) & (y <= hi)
        n = int(m.sum())
        if n == 0:
            out[name] = {"n": 0, "mae": None, "rmse": None, "bias": None, "share_underestimated": None,
                         "mean_true": None, "mean_pred": None}
            continue
        err = p[m] - y[m]
        out[name] = {
            "n": n,
            "mae": float(np.abs(err).mean()),
            "rmse": float(np.sqrt((err ** 2).mean())),
            "bias": float(err.mean()),
            "share_underestimated": float((err < 0).mean()),
            "mean_true": float(y[m].mean()),
            "mean_pred": float(p[m].mean()),
        }
    return out


def global_metrics(y_true: Any, y_pred: Any) -> dict[str, float]:
    """RMSE, MAE, R², MedAE y sesgo (sin ponderar)."""
    return regression_metrics(y_true, y_pred)


# ---------------------------------------------------------------------------
# Piezas de análisis
# ---------------------------------------------------------------------------
def _seg_stats(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    n = len(y)
    if n == 0:
        return {"n": 0}
    err = pred - y
    return {
        "n": n,
        "mean_true": float(y.mean()),
        "mean_pred": float(pred.mean()),
        "mae": float(np.abs(err).mean()),
        "rmse": float(np.sqrt((err ** 2).mean())),
        "bias": float(err.mean()),
        "share_underestimated": float((err < 0).mean()),
    }


def segment_errors(df: pd.DataFrame, pred: np.ndarray) -> dict[str, Any]:
    """Errores por perfil y por dificultad (predicción ya recortada)."""
    y = df[TARGET_COLUMN].to_numpy(dtype=float)
    out: dict[str, Any] = {"by_profile": {}, "by_difficulty": {}}
    if PROFILE_COLUMN in df.columns:
        for prof in ("principiante", "intermedio", "avanzado"):
            m = (df[PROFILE_COLUMN] == prof).to_numpy()
            out["by_profile"][prof] = _seg_stats(y[m], pred[m])
    for d in range(1, 6):
        m = (df["difficulty"] == d).to_numpy()
        out["by_difficulty"][str(d)] = _seg_stats(y[m], pred[m])
    return out


def residual_analysis(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    err = pred - y
    counts, _ = np.histogram(err, bins=RESIDUAL_BIN_EDGES)
    labels = [f"({'-inf' if np.isinf(lo) else lo}, {'inf' if np.isinf(hi) else hi}]"
              for lo, hi in zip(RESIDUAL_BIN_EDGES[:-1], RESIDUAL_BIN_EDGES[1:])]
    return {
        "definition": "error = predicho (recortado) − real",
        "mean": float(err.mean()),
        "std": float(err.std(ddof=1)),
        "min": float(err.min()),
        "max": float(err.max()),
        "percentiles": {str(p): float(np.percentile(err, p)) for p in PERCENTILES},
        "histogram": {lab: int(c) for lab, c in zip(labels, counts)},
    }


def actual_vs_predicted(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    table = {}
    for v in sorted(np.unique(y)):
        m = y == v
        table[str(int(v))] = {
            "n": int(m.sum()),
            "pred_mean": float(pred[m].mean()),
            "pred_std": float(pred[m].std(ddof=1)) if m.sum() > 1 else None,
            "pred_min": float(pred[m].min()),
            "pred_max": float(pred[m].max()),
        }
    return table


def underestimation_verdict(seg: dict[str, Any]) -> str:
    hi = seg["6-10"]
    if not hi["n"]:
        return "Sin filas en 6-10."
    under = hi["bias"] < 0
    return (f"En 6-10 (n={hi['n']}) el sesgo medio es {hi['bias']:.3f} intentos (media real {hi['mean_true']:.2f}, "
            f"media predicha {hi['mean_pred']:.2f}; {hi['share_underestimated']:.0%} de filas subestimadas): "
            + ("el modelo SUBESTIMA la cola alta." if under else "no hay subestimación media en la cola alta."))


def sample_rows(df: pd.DataFrame, raw: np.ndarray, n: int = 15, seed: int = SEED) -> list[dict[str, Any]]:
    idx = df.sample(n=min(n, len(df)), random_state=seed).index.sort_values()
    pred = clip_predictions(raw)
    rows = []
    for k in idx:
        rows.append({
            GROUP_COLUMN: df.at[k, GROUP_COLUMN], "session_id": df.at[k, "session_id"],
            PROFILE_COLUMN: df.at[k, PROFILE_COLUMN] if PROFILE_COLUMN in df.columns else None,
            "difficulty": int(df.at[k, "difficulty"]),
            "real": int(df.at[k, TARGET_COLUMN]), "raw_prediction": float(raw[k]), "predicted": float(pred[k]),
        })
    return rows


def _clipped_neg_rmse(estimator: Any, X: pd.DataFrame, y: Any) -> float:
    """Scorer: −RMSE de la predicción recortada (la que devuelve la API)."""
    pred = clip_predictions(estimator.predict(X))
    return -float(np.sqrt(np.mean((np.asarray(y, dtype=float) - pred) ** 2)))


def permutation_importances(model: Any, X: pd.DataFrame, y: pd.Series, seed: int, n_repeats: int) -> dict[str, Any]:
    res = permutation_importance(model, X, y, scoring=_clipped_neg_rmse,
                                 n_repeats=n_repeats, random_state=seed)
    mean = dict(zip(X.columns, map(float, res.importances_mean)))
    return {
        "scoring": "aumento de RMSE (predicción recortada) al permutar",
        "n_repeats": n_repeats,
        "mean": mean,
        "std": dict(zip(X.columns, map(float, res.importances_std))),
        "ranking": sorted(mean, key=lambda c: mean[c], reverse=True),
    }


# ---------------------------------------------------------------------------
# Evaluación completa sobre test
# ---------------------------------------------------------------------------
def fit_candidate(entry: dict[str, Any], train_df: pd.DataFrame, features: list[str], seed: int = SEED) -> Any:
    """Ajusta un candidato ({algorithm_id, params, weights}) sobre todo train (pesos solo en fit)."""
    y = train_df[TARGET_COLUMN]
    model = build_model(entry["algorithm_id"], entry.get("params", {}), seed)
    w = sample_weights(y, entry.get("weights", "uniform"))
    if w is None:
        return model.fit(train_df[features], y)
    return model.fit(train_df[features], y, sample_weight=w)


def evaluate_test(
    *,
    model: Any,
    features: list[str],
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    references: dict[str, dict[str, Any]],
    seed: int = SEED,
    perm_repeats: int = 20,
) -> dict[str, Any]:
    """Evaluación ÚNICA sobre test. ``references``: baselines y GBR de referencia para comparar."""
    test_df = test_df.reset_index(drop=True)
    X_test, y_test = test_df[features], test_df[TARGET_COLUMN]
    y = y_test.to_numpy(dtype=float)
    raw = np.asarray(model.predict(X_test), dtype=float)
    pred = clip_predictions(raw)

    comparison: dict[str, Any] = {}
    for name, entry in references.items():
        ref = fit_candidate(entry, train_df, features, seed)
        ref_pred = clip_predictions(ref.predict(X_test))
        comparison[name] = {
            "candidate": entry,
            "metrics": global_metrics(y, ref_pred),
            "segments": segment_metrics(y, ref_pred),
        }

    seg = segment_metrics(y, pred)
    return {
        "note": "Evaluación ÚNICA sobre test tras la selección por CV. Sin ponderar. Error = predicho − real.",
        "n_rows": len(test_df),
        "n_students": int(test_df[GROUP_COLUMN].nunique()),
        "chosen": {"metrics": raw_and_clipped_metrics(y, raw), "segments": seg},
        "comparison": comparison,
        "actual_vs_predicted": actual_vs_predicted(y, pred),
        "sample_rows": sample_rows(test_df, raw, seed=seed),
        "residuals": residual_analysis(y, pred),
        "segments_other": segment_errors(test_df, pred),
        "underestimation_verdict": underestimation_verdict(seg),
        "permutation_importance_test": permutation_importances(model, X_test, y_test, seed, perm_repeats)
        | {"note": "Descriptiva: calculada sobre TEST después de la selección; no se usó para elegir nada."},
    }


def main(argv: list[str] | None = None) -> None:
    from machine_learning.adaptive_model.inference import AdaptivePredictor

    parser = argparse.ArgumentParser(description="Evalúa una versión del motor adaptativo sobre test (SINTÉTICO).")
    parser.add_argument("--version", default=MODEL_VERSION)
    parser.add_argument("--processed-dir", type=Path, default=ADAPTIVE_PROCESSED_DIR)
    parser.add_argument("--raw", type=Path, default=ADAPTIVE_RAW)
    args = parser.parse_args(argv)

    model_path, metadata_path = model_paths("adaptive", args.version)
    predictor = AdaptivePredictor.from_files(model_path, metadata_path)
    meta = predictor.metadata
    if str(meta["version"]) != args.version:
        raise SystemExit("La versión de los metadatos no coincide con la carpeta.")
    base = training_report_base(args.version)
    report = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    if report.get("schema") != REPORT_SCHEMA:
        raise SystemExit(f"El reporte de la versión {args.version} no tiene el formato v2: no se reescribe.")
    train_path, test_path = args.processed_dir / "train.csv", args.processed_dir / "test.csv"
    if dataset_fingerprint(args.raw, train_path, test_path) != meta.get("datasets"):
        raise SystemExit("Los datasets no coinciden con los del artefacto: vuelve a ejecutar train.")
    train_df, test_df = pd.read_csv(train_path), pd.read_csv(test_path)

    result = evaluate_test(
        model=predictor.model, features=predictor.feature_names, train_df=train_df, test_df=test_df,
        references=report["selection"]["test_references"], seed=meta["seed"],
    )
    report["test"] = result
    report["summary"]["test_clipped"] = result["chosen"]["metrics"]["clipped"]
    report["summary"]["test_raw"] = result["chosen"]["metrics"]["raw"]
    report["summary"]["test_segments"] = result["chosen"]["segments"]
    report["summary"]["high_tail_underestimation_test"] = result["underestimation_verdict"]
    rp.write_report(report, base)

    m = result["chosen"]["metrics"]["clipped"]
    print(f"Modelo {meta['algorithm_id']} v{meta['version']} | pesos {meta.get('sample_weighting', {}).get('scheme')}")
    print(f"Test (recortado): RMSE {m['rmse']:.4f} MAE {m['mae']:.4f} R2 {m['r2']:.4f} sesgo {m['bias']:.4f}")
    for name, s in result["chosen"]["segments"].items():
        print(f"  {name}: n={s['n']} MAE {s['mae']:.3f} RMSE {s['rmse']:.3f} sesgo {s['bias']:.3f} "
              f"subest. {s['share_underestimated']:.0%}")
    print(result["underestimation_verdict"])
    print(f"Reporte actualizado: {base.with_suffix('.md')}")


if __name__ == "__main__":
    main()
