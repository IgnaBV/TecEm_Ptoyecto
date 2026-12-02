"""Reporte de entrenamiento del motor adaptativo v2 (JSON + Markdown).

Solo contiene datos medidos por ``train.py`` y ``evaluate.py``. El reporte de la v1
está congelado en ``reports/versions/adaptive/1.0.0/`` y no se regenera.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from machine_learning.common.reporting import markdown_table, write_json, write_markdown

SEGMENTS = ("1-2", "3-5", "6-10")


def _f(v: Any, nd: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _pct(v: Any) -> str:
    return "—" if v is None else f"{v:.0%}"


def _params(p: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in sorted(p.items())) or "—"


def segment_table(segments: dict[str, dict[str, Any]]) -> str:
    return markdown_table(
        ["Segmento", "n", "MAE", "RMSE", "Sesgo", "% subestimado", "Media real", "Media predicha"],
        [[s, segments[s]["n"], _f(segments[s]["mae"], 3), _f(segments[s]["rmse"], 3), _f(segments[s]["bias"], 3),
          _pct(segments[s]["share_underestimated"]), _f(segments[s]["mean_true"], 2), _f(segments[s]["mean_pred"], 2)]
         for s in SEGMENTS],
    )


def render_markdown(r: dict[str, Any]) -> str:
    s = r["summary"]
    cm = s["chosen_model"]
    lines: list[str] = []
    add = lines.append
    add(f"# Reporte de entrenamiento: motor adaptativo v{s['version']}")
    add("")
    add("> **DATOS SINTÉTICOS (generador v2).** Todas las cifras proceden de una simulación, no de estudiantes "
        "reales. La predicción de intentos **no** implica ninguna recompensa. Este reporte NO promueve el modelo: "
        "la promoción es un paso explícito (`manage_models promote`).")
    add("")
    add("Convención: error = predicho − real (sesgo negativo = subestimación). Métricas sobre la predicción "
        "recortada a [1, 10] y **sin ponderar**. Desviaciones con ddof=1.")
    add("")
    add("## Resumen")
    add("")
    cv = s["cv"]
    rows = [
        ["Modelo elegido", f"{cm['algorithm']} (`{cm['name']}`)"],
        ["Hiperparámetros", _params(cm["hyperparameters"])],
        ["Pesos en fit", f"{cm['weights']}: {s['sample_weighting']['description']}"],
        ["Features", ", ".join(cm["features"])],
        ["RMSE CV (media ± desv.)", f"{cv['rmse']['mean']:.4f} ± {cv['rmse']['std']:.4f}"],
        ["MAE CV", f"{cv['mae']['mean']:.4f} ± {cv['mae']['std']:.4f}"],
        ["R² CV", f"{cv['r2']['mean']:.4f} ± {cv['r2']['std']:.4f}"],
        ["Supera a todos los baselines en RMSE CV", "sí" if s["beats_all_baselines_cv_rmse"] else "NO"],
        ["Test RMSE / MAE / R² (recortado)",
         f"{s['test_clipped']['rmse']:.4f} / {s['test_clipped']['mae']:.4f} / {s['test_clipped']['r2']:.4f}"],
        ["Test sesgo (recortado)", f"{s['test_clipped']['bias']:.4f}"],
    ]
    if "artifact" in s:
        rows.append(["Artefacto (sha256)", f"`{s['artifact']['file']}` `{s['artifact']['sha256'][:16]}…`"])
    add(markdown_table(["Indicador", "Valor"], rows))
    add("")
    add(f"**Cola alta en test:** {s['high_tail_underestimation_test']}")
    add("")

    add("## Baselines y referencia (CV)")
    add("")
    ref = s["reference_best_uniform_gbr"]
    brow = [[n, _f(b["rmse"]["mean"]) + " ± " + _f(b["rmse"]["std"]), _f(b["mae"]["mean"]) + " ± " + _f(b["mae"]["std"]),
             _f(b["r2"]["mean"]) + " ± " + _f(b["r2"]["std"])] for n, b in s["baselines_cv"].items()]
    brow.append([f"Mejor GBR uniforme (`{ref['name']}`)", _f(ref["cv"]["rmse"]["mean"]) + " ± " + _f(ref["cv"]["rmse"]["std"]),
                 _f(ref["cv"]["mae"]["mean"]) + " ± " + _f(ref["cv"]["mae"]["std"]),
                 _f(ref["cv"]["r2"]["mean"]) + " ± " + _f(ref["cv"]["r2"]["std"])])
    brow.append([f"**Elegido** (`{cm['name']}`)", f"{cv['rmse']['mean']:.4f} ± {cv['rmse']['std']:.4f}",
                 f"{cv['mae']['mean']:.4f} ± {cv['mae']['std']:.4f}", f"{cv['r2']['mean']:.4f} ± {cv['r2']['std']:.4f}"])
    add(markdown_table(["Modelo", "RMSE", "MAE", "R²"], brow))
    add("")

    add("## Regla de selección")
    add("")
    sel = r["selection"]
    add(sel["rule"])
    add("")
    add(f"- Referencia (mejor GBR uniforme): `{sel['reference_best_uniform_gbr']}`; MAE CV "
        f"{_f(sel['reference_cv_mae'])}, MAE 1-2 fuera de fold {_f(sel['reference_seg12_mae'])}.")
    add(f"- Umbrales: MAE CV ≤ {_f(sel['thresholds']['max_cv_mae'])}; MAE 1-2 ≤ {_f(sel['thresholds']['max_seg12_mae'])}.")
    add(f"- Candidatos {sel['n_candidates']}, elegibles {sel['n_eligible']}. Elegido: `{sel['chosen']}`.")
    bu = sel["best_rmse_ignoring_constraints"]
    add(f"- Menor RMSE sin restricciones: `{bu['name']}` (RMSE {_f(bu['rmse'])}, MAE {_f(bu['mae'])}, MAE 1-2 "
        f"{_f(bu['seg12_mae'])}); las restricciones {'SÍ' if sel['constraints_changed_choice'] else 'no'} "
        "cambiaron la elección.")
    add("")

    add("## Configuración")
    add("")
    c = r["config"]
    add(f"- Validación: {c['cv']}. Semilla {c['seed']}. {c['evaluation']}")
    add(f"- Losses: {c['gbr_losses']}; esquemas de pesos (solo en fit): " +
        "; ".join(f"`{k}` ({v})" for k, v in c["weight_schemes"].items()))
    add(f"- Grid de GBR por loss y esquema ({c['gbr_grid_size_per_loss_and_scheme']} combinaciones): " +
        "; ".join(f"`{k}` ∈ {v}" for k, v in c["gbr_grid"].items()))
    add(f"- Candidatos: {c['n_candidates']} ({c['n_gbr_candidates']} GBR); ajustes de CV: {c['total_cv_fits']}.")
    add("")
    add("### Particiones")
    add("")
    add(markdown_table(
        ["Fold", "Filas train", "Filas val", "Estud. train", "Estud. val", "Compartidos", "Val con y≥6"],
        [[f["fold"], f["n_train_rows"], f["n_val_rows"], f["n_train_students"], f["n_val_students"],
          f["shared_students"], f["val_rows_target_ge_6"]] for f in r["cv"]["splits"]],
    ))
    add("")

    add("## Mejor configuración por loss × pesos (CV)")
    add("")
    add(markdown_table(
        ["Loss / pesos", "Hiperparámetros", "RMSE", "MAE", "R²", "MAE 1-2", "Sesgo 6-10", "% subest. 6-10"],
        [[k, _params({p: v for p, v in e["params"].items() if p != "loss"}),
          f"{e['cv']['mean']['rmse']:.4f} ± {e['cv']['std']['rmse']:.4f}", _f(e["cv"]["mean"]["mae"]),
          _f(e["cv"]["mean"]["r2"]), _f(e["segments_oof"]["1-2"]["mae"], 3), _f(e["segments_oof"]["6-10"]["bias"], 3),
          _pct(e["segments_oof"]["6-10"]["share_underestimated"])]
         for k, e in r["cv"]["best_by_loss_and_weights"].items()],
    ))
    add("")

    add("## Métricas por segmento en CV (fuera de fold)")
    add("")
    add(f"### Elegido (`{cm['name']}`)")
    add("")
    add(segment_table(s["cv_segments_oof"]))
    add("")
    add(f"### Mejor GBR uniforme (`{ref['name']}`)")
    add("")
    add(segment_table(ref["segments_oof"]))
    add("")
    for n, b in r["cv"]["baselines"].items():
        add(f"### {n}")
        add("")
        add(segment_table(b["segments_oof"]))
        add("")

    t = r.get("test", {})
    if t:
        add(f"## Test ({t['n_rows']} filas, {t['n_students']} estudiantes; evaluación única)")
        add("")
        trows = []
        for label, m in (("Elegido (crudo)", t["chosen"]["metrics"]["raw"]),
                         ("Elegido (recortado)", t["chosen"]["metrics"]["clipped"])):
            trows.append([label, _f(m["rmse"]), _f(m["mae"]), _f(m["r2"]), _f(m["bias"])])
        for n, e in t["comparison"].items():
            m = e["metrics"]
            trows.append([n, _f(m["rmse"]), _f(m["mae"]), _f(m["r2"]), _f(m["bias"])])
        add(markdown_table(["Modelo", "RMSE", "MAE", "R²", "Sesgo"], trows))
        add("")
        add("### Segmentos en test (elegido)")
        add("")
        add(segment_table(t["chosen"]["segments"]))
        add("")
        add("### Segmentos en test (mejor GBR uniforme)")
        add("")
        add(segment_table(t["comparison"]["best_uniform_gbr"]["segments"]))
        add("")
        add("### Errores por perfil y dificultad (test, elegido)")
        add("")
        so = t["segments_other"]
        add(markdown_table(
            ["Segmento", "n", "MAE", "RMSE", "Sesgo", "% subest."],
            [[f"{kind} {k}", v["n"], _f(v.get("mae"), 3), _f(v.get("rmse"), 3), _f(v.get("bias"), 3),
              _pct(v.get("share_underestimated"))]
             for kind, key in (("perfil", "by_profile"), ("difficulty", "by_difficulty"))
             for k, v in so[key].items()],
        ))
        add("")
        add("### Real frente a predicho (test)")
        add("")
        add(markdown_table(
            ["Real", "n", "Pred. media", "Pred. mín", "Pred. máx"],
            [[k, v["n"], _f(v["pred_mean"], 2), _f(v["pred_min"], 2), _f(v["pred_max"], 2)]
             for k, v in t["actual_vs_predicted"].items()],
        ))
        add("")

    add("## Importancia por permutación")
    add("")
    pcv = r["cv"]["permutation_importance_cv"]
    rows = []
    pt = t.get("permutation_importance_test", {}) if t else {}
    for f in pcv["ranking"]:
        rows.append([f, f"{pcv['mean_over_folds'][f]:.4f} ± {pcv['std_over_folds'][f]:.4f}",
                     _f(pt.get("mean", {}).get(f))])
    add(markdown_table(["Feature", "CV fuera de fold (aumento de RMSE)", "Test (descriptiva)"], rows))
    add("")

    add("## Tiempos")
    add("")
    tm = r["timing_seconds"]
    add(f"CV {tm['cv']:.1f} s · permutación CV {tm['permutation_cv']:.1f} s · evaluación test "
        f"{tm['test_evaluation']:.1f} s · total {tm['total']:.1f} s (n_jobs={tm['n_jobs']}).")
    add("")
    add("## Limitaciones")
    add("")
    for lim in r["limitations"]:
        add(f"- {lim}")
    return "\n".join(lines)


def write_report(report: dict[str, Any], base: Path) -> tuple[Path, Path]:
    j = write_json(base.with_suffix(".json"), report)
    m = write_markdown(base.with_suffix(".md"), render_markdown(report))
    return j, m
