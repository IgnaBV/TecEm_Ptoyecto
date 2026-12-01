"""Evaluación final del motor adaptativo sobre TEST (Fase 3).

El test solo se usa aquí, después de la selección: nada de lo que se calcula en este
módulo interviene en la elección de modelo, variante ni hiperparámetros. Las
importancias sobre test son descriptivas.

Convención de signo: ``error = predicho − real``. Un sesgo NEGATIVO significa que el
modelo SUBESTIMA los intentos.

Uso independiente (requiere haber ejecutado ``train`` antes)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.evaluate

Carga el artefacto con verificación de hash, comprueba que los datasets coinciden con
los de los metadatos, recalcula la evaluación y actualiza la sección ``test`` del
reporte de entrenamiento.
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
    ALGORITHMS,
    GROUP_COLUMN,
    PROFILE_COLUMN,
    SEED,
    VARIANTS,
    build_model,
    clip_predictions,
    raw_and_clipped_metrics,
)
from machine_learning.adaptive_model.preprocessing import TARGET_COLUMN
from machine_learning.common.artifacts import dataset_fingerprint
from machine_learning.common.paths import (
    ADAPTIVE_METADATA_FILE,
    ADAPTIVE_MODEL_FILE,
    ADAPTIVE_PROCESSED_DIR,
    ADAPTIVE_RAW,
    ADAPTIVE_TRAINING_REPORT,
)

TARGET_BINS: list[tuple[str, int, int]] = [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10)]
RESIDUAL_BIN_EDGES = [-np.inf, -5, -3, -2, -1, -0.5, 0.5, 1, 2, 3, 5, np.inf]
PERCENTILES = [1, 5, 10, 25, 50, 75, 90, 95, 99]


# ---------------------------------------------------------------------------
# Piezas de análisis
# ---------------------------------------------------------------------------
def _seg_stats(y: np.ndarray, pred: np.ndarray, raw: np.ndarray) -> dict[str, Any]:
    n = len(y)
    if n == 0:
        return {"n": 0}
    err = pred - y
    return {
        "n": n,
        "mean_true": float(y.mean()),
        "mean_pred": float(pred.mean()),
        "mae": float(np.abs(err).mean()),
        "bias": float(err.mean()),
        "mae_raw": float(np.abs(raw - y).mean()),
        "bias_raw": float((raw - y).mean()),
        "share_underestimated": float((err < 0).mean()),
    }


def segment_errors(df: pd.DataFrame, raw: np.ndarray) -> dict[str, Any]:
    """MAE y sesgo (predicho − real) por perfil, dificultad y tramo del objetivo (predicción recortada)."""
    y = df[TARGET_COLUMN].to_numpy(dtype=float)
    pred = clip_predictions(raw)
    out: dict[str, Any] = {"by_profile": {}, "by_difficulty": {}, "by_target_bin": {}}
    for prof in ("principiante", "intermedio", "avanzado"):
        m = (df[PROFILE_COLUMN] == prof).to_numpy()
        out["by_profile"][prof] = _seg_stats(y[m], pred[m], raw[m])
    for d in range(1, 6):
        m = (df["difficulty"] == d).to_numpy()
        out["by_difficulty"][str(d)] = _seg_stats(y[m], pred[m], raw[m])
    for name, lo, hi in TARGET_BINS:
        m = (y >= lo) & (y <= hi)
        out["by_target_bin"][name] = _seg_stats(y[m], pred[m], raw[m])
    return out


def residual_analysis(y: np.ndarray, pred: np.ndarray) -> dict[str, Any]:
    err = pred - y
    counts, _ = np.histogram(err, bins=RESIDUAL_BIN_EDGES)
    labels = []
    for lo, hi in zip(RESIDUAL_BIN_EDGES[:-1], RESIDUAL_BIN_EDGES[1:]):
        labels.append(f"({'-inf' if np.isinf(lo) else lo}, {'inf' if np.isinf(hi) else hi}]")
    return {
        "definition": "error = predicho (recortado) − real",
        "mean": float(err.mean()),
        "std": float(err.std(ddof=1)),
        "min": float(err.min()),
        "max": float(err.max()),
        "percentiles": {str(p): float(np.percentile(err, p)) for p in PERCENTILES},
        "histogram": {lab: int(c) for lab, c in zip(labels, counts)},
    }


def actual_vs_predicted(y: np.ndarray, raw: np.ndarray) -> dict[str, Any]:
    pred = clip_predictions(raw)
    table = {}
    for v in sorted(np.unique(y)):
        m = y == v
        table[str(int(v))] = {
            "n": int(m.sum()),
            "pred_mean": float(pred[m].mean()),
            "pred_std": float(pred[m].std(ddof=1)) if m.sum() > 1 else None,
            "pred_min": float(pred[m].min()),
            "pred_max": float(pred[m].max()),
            "raw_mean": float(raw[m].mean()),
        }
    return table


def underestimation_check(y: np.ndarray, raw: np.ndarray) -> dict[str, Any]:
    pred = clip_predictions(raw)
    out: dict[str, Any] = {}
    for name, mask in (("6-10", y >= 6), ("ge_4", y >= 4), ("eq_10_censored", y == 10), ("1-2", y <= 2)):
        n = int(mask.sum())
        out[name] = {
            "n": n,
            "mean_true": float(y[mask].mean()) if n else None,
            "mean_pred": float(pred[mask].mean()) if n else None,
            "bias": float((pred[mask] - y[mask]).mean()) if n else None,
            "share_underestimated": float((pred[mask] < y[mask]).mean()) if n else None,
            "max_pred": float(pred[mask].max()) if n else None,
        }
    hi = out["6-10"]
    under = hi["n"] > 0 and hi["bias"] < 0
    out["underestimates_high_tail"] = bool(under)
    out["verdict"] = (
        f"En 6-10 (n={hi['n']}) el sesgo medio es {hi['bias']:.3f} intentos "
        f"(media real {hi['mean_true']:.2f}, media predicha {hi['mean_pred']:.2f}; "
        f"{hi['share_underestimated']:.0%} de filas subestimadas): "
        + ("el modelo SUBESTIMA la cola alta." if under else "no hay subestimación media en la cola alta.")
        if hi["n"] else "Sin filas en 6-10."
    )
    return out


def sample_rows(df: pd.DataFrame, raw: np.ndarray, n: int = 15, seed: int = SEED) -> list[dict[str, Any]]:
    idx = df.sample(n=min(n, len(df)), random_state=seed).index.sort_values()
    pred = clip_predictions(raw)
    pos = {i: k for k, i in enumerate(df.index)}
    rows = []
    for i in idx:
        k = pos[i]
        rows.append({
            GROUP_COLUMN: df.at[i, GROUP_COLUMN], "session_id": df.at[i, "session_id"],
            PROFILE_COLUMN: df.at[i, PROFILE_COLUMN], "difficulty": int(df.at[i, "difficulty"]),
            "real": int(df.at[i, TARGET_COLUMN]), "raw_prediction": float(raw[k]), "predicted": float(pred[k]),
        })
    return rows


def _importances(model: Any, algorithm_id: str, X: pd.DataFrame, y: pd.Series, seed: int,
                 n_repeats: int, best_gbr_params: dict[str, Any], train_df: pd.DataFrame) -> dict[str, Any]:
    perm = permutation_importance(model, X, y, scoring="neg_mean_absolute_error",
                                  n_repeats=n_repeats, random_state=seed)
    out: dict[str, Any] = {
        "permutation_test": {
            "note": "Descriptiva: calculada sobre TEST después de la selección; no se usó para elegir nada.",
            "scoring": "aumento de MAE al permutar",
            "n_repeats": n_repeats,
            "mean": dict(zip(X.columns, map(float, perm.importances_mean))),
            "std": dict(zip(X.columns, map(float, perm.importances_std))),
        }
    }
    if algorithm_id == "gradient_boosting_regressor":
        gbr = model
        source = "modelo elegido"
    else:
        gbr = build_model("gradient_boosting_regressor", best_gbr_params, seed).fit(
            train_df[list(X.columns)], train_df[TARGET_COLUMN])
        source = "mejor GBR de la variante elegida (no es el modelo elegido)"
    out["impurity_gbr"] = {
        "source": source,
        "warning": ("La importancia por impureza se calcula sobre train, está sesgada hacia features continuas "
                    "con muchos cortes posibles y no mide el efecto sobre el error fuera de muestra."),
        "values": dict(zip(X.columns, map(float, gbr.feature_importances_))),
    }
    if algorithm_id == "linear_regression":
        out["linear_coefficients"] = {
            "note": "Coeficientes sin escalar: dependen de las unidades de cada feature.",
            "intercept": float(model.intercept_),
            "values": dict(zip(X.columns, map(float, model.coef_))),
        }
    return out


# ---------------------------------------------------------------------------
# Evaluación completa
# ---------------------------------------------------------------------------
def evaluate_test(
    *,
    model: Any,
    algorithm_id: str,
    features: list[str],
    variant: str,
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    candidates: dict[str, dict[str, dict[str, Any]]],
    seed: int = SEED,
    perm_repeats: int = 20,
) -> dict[str, Any]:
    test_df = test_df.reset_index(drop=True)
    X_test, y_test = test_df[features], test_df[TARGET_COLUMN]
    y = y_test.to_numpy(dtype=float)
    raw = np.asarray(model.predict(X_test), dtype=float)

    comparison: dict[str, Any] = {}
    for v in VARIANTS:
        feats = list(VARIANTS[v])
        comparison[v] = {}
        for algo in ALGORITHMS:
            m = build_model(algo, candidates[v][algo], seed).fit(train_df[feats], train_df[TARGET_COLUMN])
            comparison[v][algo] = raw_and_clipped_metrics(y, m.predict(test_df[feats]))
            comparison[v][algo]["params"] = candidates[v][algo]

    return {
        "note": "Evaluación ÚNICA sobre test tras la selección por CV. Error = predicho − real.",
        "n_rows": len(test_df),
        "n_students": int(test_df[GROUP_COLUMN].nunique()),
        "chosen": {
            "algorithm_id": algorithm_id, "variant": variant,
            "metrics": raw_and_clipped_metrics(y, raw),
        },
        "comparison": comparison,
        "actual_vs_predicted": actual_vs_predicted(y, raw),
        "sample_rows": sample_rows(test_df, raw, seed=seed),
        "residuals": residual_analysis(y, clip_predictions(raw)),
        "residuals_raw": residual_analysis(y, raw) | {"definition": "error = predicho (crudo) − real"},
        "segments": segment_errors(test_df, raw),
        "underestimation": underestimation_check(y, raw),
        "importances": _importances(model, algorithm_id, X_test, y_test, seed, perm_repeats,
                                    candidates[variant]["gradient_boosting_regressor"], train_df),
    }


def main(argv: list[str] | None = None) -> None:
    from machine_learning.adaptive_model.inference import AdaptivePredictor

    parser = argparse.ArgumentParser(description="Evalúa el artefacto adaptativo sobre test (datos SINTÉTICOS).")
    parser.add_argument("--processed-dir", type=Path, default=ADAPTIVE_PROCESSED_DIR)
    parser.add_argument("--model-path", type=Path, default=ADAPTIVE_MODEL_FILE)
    parser.add_argument("--metadata-path", type=Path, default=ADAPTIVE_METADATA_FILE)
    parser.add_argument("--report-base", type=Path, default=ADAPTIVE_TRAINING_REPORT)
    args = parser.parse_args(argv)

    predictor = AdaptivePredictor.from_files(args.model_path, args.metadata_path)
    meta = predictor.metadata
    train_path, test_path = args.processed_dir / "train.csv", args.processed_dir / "test.csv"
    current = dataset_fingerprint(ADAPTIVE_RAW, train_path, test_path)
    if current != meta.get("datasets"):
        raise SystemExit("Los datasets no coinciden con los del artefacto: vuelve a ejecutar train.")
    report_json = args.report_base.with_suffix(".json")
    report = json.loads(report_json.read_text(encoding="utf-8"))
    train_df, test_df = pd.read_csv(train_path), pd.read_csv(test_path)

    result = evaluate_test(
        model=predictor.model, algorithm_id=meta["algorithm_id"], features=predictor.feature_names,
        variant=report["selection"]["chosen_variant"], train_df=train_df, test_df=test_df,
        candidates=report["selection"]["candidates"], seed=meta["seed"],
    )
    report["test"] = result
    report["summary"]["test_raw"] = result["chosen"]["metrics"]["raw"]
    report["summary"]["test_clipped"] = result["chosen"]["metrics"]["clipped"]
    report["summary"]["high_tail_underestimation"] = result["underestimation"]["verdict"]
    rp.write_report(report, args.report_base)

    raw, clipped = result["chosen"]["metrics"]["raw"], result["chosen"]["metrics"]["clipped"]
    print(f"Modelo {meta['algorithm_id']} v{meta['version']} | features: {predictor.feature_names}")
    for name, m in (("crudo", raw), ("recortado", clipped)):
        print(f"Test {name:9s}: MAE {m['mae']:.4f} RMSE {m['rmse']:.4f} R2 {m['r2']:.4f} "
              f"MedAE {m['medae']:.4f} sesgo {m['bias']:.4f}")
    print(result["underestimation"]["verdict"])
    for name, seg in result["segments"]["by_target_bin"].items():
        print(f"  tramo {name}: n={seg['n']} MAE {seg['mae']:.3f} sesgo {seg['bias']:.3f}")


if __name__ == "__main__":
    main()
