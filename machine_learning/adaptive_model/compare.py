"""Comparación v1 frente a v2 del motor adaptativo (``docs/CONTRACT_PHASE3_1.md`` §4).

Carga las dos versiones archivadas con ``AdaptivePredictor`` (verificación de SHA-256)
y las evalúa sobre los MISMOS conjuntos: el test v1 (``data/v1/processed/test.csv``) y
el test v2 (``data/processed/test.csv``). Las features son las mismas en ambas
versiones (7, sin ``ranking_percentile``).

Advertencias que se escriben en el reporte:
- La v1 se entrenó con la distribución del generador v1 (80 estudiantes, objetivo
  geométrico); el test v2 no existía para la v1 y sigue otra distribución.
- La v2 se entrenó con el generador v2: el test v1 también está fuera de su distribución
  de entrenamiento.
- Los ``student_id`` se repiten entre generadores pero son estudiantes simulados
  distintos (no hay fuga: ningún estudiante del test v1 está en el train v2).

Determinista: sin marcas de tiempo; mismas entradas → mismo JSON y Markdown.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.compare
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from machine_learning.adaptive_model import evaluate as ev
from machine_learning.adaptive_model.inference import AdaptivePredictor
from machine_learning.adaptive_model.models import SEED, build_model, clip_predictions
from machine_learning.adaptive_model.preprocessing import TARGET_COLUMN
from machine_learning.common.artifacts import sha256_file
from machine_learning.common.model_versions import model_paths, report_dir
from machine_learning.common.paths import ADAPTIVE_PROCESSED_DIR, ADAPTIVE_V1_DATA_DIR, COMPARISONS_DIR
from machine_learning.common.reporting import markdown_table, write_json, write_markdown

V1, V2 = "1.0.0", "2.0.0"
OUTPUT_NAME = "adaptive_v1_vs_v2"
SEG12_MAX_DEGRADATION = 0.25  # "no degrada en exceso" el segmento 1-2: MAE 1-2 de v2 ≤ 1,25 × v1
WARNINGS = [
    "DATOS SINTÉTICOS: ambas versiones se entrenaron y evalúan con simulaciones, no con estudiantes reales.",
    "La v1 se entrenó con la distribución del generador v1 (767 filas, 80 estudiantes, objetivo geométrico). "
    "El test v2 no existía para la v1 y sigue la distribución del generador v2.",
    "La v2 se entrenó con el generador v2: el test v1 también está fuera de su distribución de entrenamiento.",
    "Los student_id se repiten entre generadores, pero son estudiantes simulados distintos: ningún estudiante del "
    "test v1 está en el train v2 ni viceversa.",
    "La CV de cada versión procede de su propio reporte y se calculó sobre SU train (distinto en v1 y v2): no es "
    "comparable directamente. La v1 seleccionó por MAE con predicción cruda; la v2 por RMSE con predicción recortada.",
]


def default_sets() -> dict[str, Path]:
    return {
        "test_v1": ADAPTIVE_V1_DATA_DIR / "processed" / "test.csv",
        "test_v2": ADAPTIVE_PROCESSED_DIR / "test.csv",
    }


def load_predictor(version: str, models_dir: Path | None = None) -> AdaptivePredictor:
    mp, md = model_paths("adaptive", version) if models_dir is None else model_paths("adaptive", version, models_dir)
    return AdaptivePredictor.from_files(mp, md)


def predict_frame(predictor: AdaptivePredictor, df: pd.DataFrame) -> np.ndarray:
    """Predicción recortada fila a fila con la misma lógica que ``AdaptivePredictor.predict``."""
    raw = np.asarray(predictor.model.predict(df[predictor.feature_names]), dtype=float)
    return np.clip(raw, predictor.clip_min, predictor.clip_max)


def evaluate_on(predictor: AdaptivePredictor, df: pd.DataFrame) -> dict[str, Any]:
    y = df[TARGET_COLUMN].to_numpy(dtype=float)
    pred = predict_frame(predictor, df)
    g = ev.global_metrics(y, pred)
    return {"metrics": {k: g[k] for k in ("rmse", "mae", "r2", "medae", "bias")},
            "segments": ev.segment_metrics(y, pred)}


def _cv_from_report(version: str, reports_dir: Path | None) -> dict[str, Any]:
    base = (report_dir("adaptive", version) if reports_dir is None else report_dir("adaptive", version, reports_dir))
    path = base / "adaptive_training_report.json"
    if not path.is_file():
        return {"available": False}
    s = json.loads(path.read_text(encoding="utf-8"))["summary"]
    if "cv" in s:  # formato v2
        return {"available": True, "source": f"reports/versions/adaptive/{version}", "prediction": "recortada",
                "selection_metric": "rmse",
                **{m: s["cv"][m] for m in ("rmse", "mae", "r2")}, "segments_oof": s.get("cv_segments_oof"),
                "baselines": s.get("baselines_cv")}
    return {"available": True, "source": f"reports/versions/adaptive/{version}", "prediction": "cruda",
            "selection_metric": "mae",
            "rmse": s["cv_rmse"], "mae": s["cv_mae"], "r2": s["cv_r2"], "segments_oof": None,
            "baselines": {"dummy_median": {"mae": s["baseline"]["cv_mae"]}}}


def v1_config_on_v2_train(v1: AdaptivePredictor, train_v2: pd.DataFrame) -> dict[str, Any]:
    """CV (GroupKFold 5 por student_id) de los HIPERPARÁMETROS de la v1 reentrenados con el train v2.

    Separa el efecto de los datos del de la configuración. No es la v1 (que se entrenó con datos v1).
    """
    from machine_learning.adaptive_model.train import make_cv_splits

    params = {k: v for k, v in v1.metadata["hyperparameters"].items() if k != "random_state"}
    X, y = train_v2[v1.feature_names], train_v2[TARGET_COLUMN]
    oof = np.full(len(y), np.nan)
    per_fold = []
    for tr, va in make_cv_splits(train_v2):
        m = build_model(v1.algorithm_id, params, SEED).fit(X.iloc[tr], y.iloc[tr])
        p = clip_predictions(m.predict(X.iloc[va]))
        oof[va] = p
        per_fold.append(ev.global_metrics(y.iloc[va], p))
    return {
        "algorithm_id": v1.algorithm_id, "params": params,
        **{k: {"mean": float(np.mean([f[k] for f in per_fold])), "std": float(np.std([f[k] for f in per_fold], ddof=1))}
           for k in ("rmse", "mae", "r2")},
        "segments_oof": ev.segment_metrics(y, oof),
    }


def promotion_check(sets: dict[str, Any], cv_v2: dict[str, Any]) -> dict[str, Any]:
    """Criterios del contrato §5 (adaptativo). Solo informa: NO promueve."""
    crit: dict[str, Any] = {}
    if cv_v2.get("available") and cv_v2.get("baselines"):
        rm = cv_v2["rmse"]["mean"]
        crit["cv_rmse_beats_all_baselines"] = all(rm < b["rmse"]["mean"] for b in cv_v2["baselines"].values())
    else:
        crit["cv_rmse_beats_all_baselines"] = None
    for name, s in sets.items():
        a, b = s["v1"], s["v2"]
        crit[f"rmse_improves_on_{name}"] = b["metrics"]["rmse"] < a["metrics"]["rmse"]
        hi_a, hi_b = a["segments"]["6-10"], b["segments"]["6-10"]
        crit[f"reduces_6_10_underestimation_on_{name}"] = (
            hi_a["n"] > 0 and hi_b["bias"] > hi_a["bias"] and hi_b["share_underestimated"] <= hi_a["share_underestimated"]
        )
        lo_a, lo_b = a["segments"]["1-2"], b["segments"]["1-2"]
        crit[f"seg_1_2_not_degraded_on_{name}"] = lo_b["mae"] <= lo_a["mae"] * (1 + SEG12_MAX_DEGRADATION)
    meets = all(v is True for v in crit.values())
    return {
        "rule": ("Contrato §5: RMSE de CV de v2 < todos los baselines; RMSE de v2 < v1 en los conjuntos comunes; "
                 "menor subestimación en 6-10 (sesgo menos negativo y % subestimado no mayor) en ambos; y el MAE "
                 f"1-2 de v2 no supera en más de un {SEG12_MAX_DEGRADATION:.0%} al de v1 en ambos."),
        "criteria": crit,
        "meets_all": meets,
        "decision": "La decisión de promover la toma el responsable de la fase; este script NO promueve.",
    }


def compare(
    output_dir: Path = COMPARISONS_DIR,
    sets: dict[str, Path] | None = None,
    models_dir: Path | None = None,
    reports_dir: Path | None = None,
    train_v2_path: Path | None = None,
) -> dict[str, Any]:
    sets = sets or default_sets()
    predictors = {"v1": load_predictor(V1, models_dir), "v2": load_predictor(V2, models_dir)}
    if predictors["v1"].feature_names != predictors["v2"].feature_names:
        raise ValueError("v1 y v2 usan features distintas: la comparación directa no es válida.")
    results: dict[str, Any] = {}
    for name, path in sets.items():
        df = pd.read_csv(path)
        results[name] = {
            "file": f"{path.parent.parent.name}/{path.parent.name}/{path.name}",
            "sha256": sha256_file(path),
            "n_rows": len(df), "n_students": int(df["student_id"].nunique()),
            "v1": evaluate_on(predictors["v1"], df),
            "v2": evaluate_on(predictors["v2"], df),
        }
    cv = {"v1": _cv_from_report(V1, reports_dir), "v2": _cv_from_report(V2, reports_dir)}
    train_v2 = pd.read_csv(train_v2_path or ADAPTIVE_PROCESSED_DIR / "train.csv")
    out = {
        "engine": "adaptive",
        "versions": {
            k: {"version": p.version, "algorithm_id": p.algorithm_id,
                "hyperparameters": p.metadata["hyperparameters"], "features": p.feature_names,
                "sample_weighting": p.metadata.get("sample_weighting", {"scheme": "uniform (v1)"}).get("scheme"),
                "sha256": p.metadata["artifact"]["sha256"]}
            for k, p in predictors.items()
        },
        "warnings": WARNINGS,
        "evaluation": "Predicción recortada a [1, 10], sin ponderar. Error = predicho − real.",
        "sets": results,
        "cv_from_reports": cv,
        "v1_config_retrained_on_v2_train_cv": v1_config_on_v2_train(predictors["v1"], train_v2),
        "promotion_check": promotion_check(results, cv["v2"]),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / f"{OUTPUT_NAME}.json", out)
    write_markdown(output_dir / f"{OUTPUT_NAME}.md", render_markdown(out))
    return out


def _f(v: Any, nd: int = 4) -> str:
    return "—" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def render_markdown(r: dict[str, Any]) -> str:
    L: list[str] = []
    add = L.append
    add("# Comparación del motor adaptativo: v1 (1.0.0) frente a v2 (2.0.0)")
    add("")
    add("> **DATOS SINTÉTICOS.** Comparación sobre los mismos conjuntos. Este reporte NO promueve ninguna versión.")
    add("")
    add("## Advertencias")
    add("")
    for w in r["warnings"]:
        add(f"- {w}")
    add("")
    add("## Versiones")
    add("")
    add(markdown_table(
        ["", "Versión", "Algoritmo", "Hiperparámetros", "Pesos", "sha256"],
        [[k, v["version"], v["algorithm_id"], ", ".join(f"{a}={b}" for a, b in sorted(v["hyperparameters"].items())),
          v["sample_weighting"], f"`{v['sha256'][:16]}…`"] for k, v in r["versions"].items()],
    ))
    add("")
    add(f"{r['evaluation']}")
    add("")
    for name, s in r["sets"].items():
        add(f"## {name} (`{s['file']}`; {s['n_rows']} filas, {s['n_students']} estudiantes)")
        add("")
        add(markdown_table(
            ["Versión", "RMSE", "MAE", "R²", "MedAE", "Sesgo"],
            [[v, *(_f(s[v]["metrics"][m]) for m in ("rmse", "mae", "r2", "medae", "bias"))] for v in ("v1", "v2")],
        ))
        add("")
        add(markdown_table(
            ["Segmento", "Versión", "n", "MAE", "RMSE", "Sesgo", "% subest.", "Media real", "Media pred."],
            [[seg, v, s[v]["segments"][seg]["n"], _f(s[v]["segments"][seg]["mae"], 3),
              _f(s[v]["segments"][seg]["rmse"], 3), _f(s[v]["segments"][seg]["bias"], 3),
              "—" if s[v]["segments"][seg]["share_underestimated"] is None
              else f"{s[v]['segments'][seg]['share_underestimated']:.0%}",
              _f(s[v]["segments"][seg]["mean_true"], 2), _f(s[v]["segments"][seg]["mean_pred"], 2)]
             for seg in ("1-2", "3-5", "6-10") for v in ("v1", "v2")],
        ))
        add("")
    add("## Validación cruzada (de los reportes de cada versión; cada una sobre SU train)")
    add("")
    rows = []
    for v, c in r["cv_from_reports"].items():
        if c.get("available"):
            rows.append([v, c["prediction"], c["selection_metric"],
                         f"{c['rmse']['mean']:.4f} ± {c['rmse']['std']:.4f}",
                         f"{c['mae']['mean']:.4f} ± {c['mae']['std']:.4f}", f"{c['r2']['mean']:.4f} ± {c['r2']['std']:.4f}"])
    vc = r["v1_config_retrained_on_v2_train_cv"]
    rows.append(["hiperparámetros v1 reentrenados con train v2", "recortada", "—",
                 f"{vc['rmse']['mean']:.4f} ± {vc['rmse']['std']:.4f}", f"{vc['mae']['mean']:.4f} ± {vc['mae']['std']:.4f}",
                 f"{vc['r2']['mean']:.4f} ± {vc['r2']['std']:.4f}"])
    add(markdown_table(["Versión", "Predicción", "Selección", "RMSE", "MAE", "R²"], rows))
    add("")
    add("La fila «hiperparámetros v1 reentrenados con train v2» usa las mismas particiones que la CV de la v2: "
        "separa el efecto de los datos del de la configuración.")
    add("")
    pc = r["promotion_check"]
    add("## Criterios de promoción (contrato §5)")
    add("")
    add(pc["rule"])
    add("")
    add(markdown_table(["Criterio", "Cumple"], [[k, {True: "sí", False: "NO", None: "—"}[v]]
                                               for k, v in pc["criteria"].items()]))
    add("")
    add(f"**Cumple todos: {'sí' if pc['meets_all'] else 'NO'}.** {pc['decision']}")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compara v1 y v2 del motor adaptativo (SINTÉTICO).")
    parser.add_argument("--output-dir", type=Path, default=COMPARISONS_DIR)
    args = parser.parse_args(argv)
    out = compare(args.output_dir)
    for name, s in out["sets"].items():
        for v in ("v1", "v2"):
            m, hi = s[v]["metrics"], s[v]["segments"]["6-10"]
            print(f"{name} {v}: RMSE {m['rmse']:.4f} MAE {m['mae']:.4f} R2 {m['r2']:.4f} | 6-10 sesgo {hi['bias']:.3f}")
    print(f"Cumple criterios §5: {out['promotion_check']['meets_all']} {out['promotion_check']['criteria']}")
    print(f"-> {args.output_dir / (OUTPUT_NAME + '.md')}")


if __name__ == "__main__":
    main()
