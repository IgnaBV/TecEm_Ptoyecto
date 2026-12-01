"""Reporte de entrenamiento del motor adaptativo (JSON + Markdown).

Solo contiene datos medidos por ``train.py`` y ``evaluate.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from machine_learning.common.reporting import markdown_table, write_json, write_markdown

METRIC_LABELS = [("mae", "MAE"), ("rmse", "RMSE"), ("r2", "R²"), ("medae", "MedAE"), ("bias", "Sesgo")]


def _f(v: Any, nd: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def _pm(mean: dict[str, float], std: dict[str, float], key: str) -> str:
    return f"{mean[key]:.4f} ± {std[key]:.4f}"


def _params(p: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in sorted(p.items())) or "—"


def render_markdown(r: dict[str, Any]) -> str:
    s = r["summary"]
    lines: list[str] = []
    add = lines.append
    add("# Reporte de entrenamiento: motor adaptativo")
    add("")
    add("> **DATOS SINTÉTICOS.** Todas las cifras proceden de una simulación, no de estudiantes reales. "
        "La predicción de intentos **no** implica ninguna recompensa: la política de recompensas es posterior.")
    add("")
    add("Convención: error = predicho − real (un sesgo negativo = subestimación). Desviaciones con ddof=1.")
    add("")

    # Resumen
    cm = s["chosen_model"]
    add("## Resumen")
    add("")
    add(markdown_table(["Indicador", "Valor"], [
        ["Modelo elegido", f"{cm['algorithm']} (`{cm['algorithm_id']}`), variante {cm['variant']}"],
        ["Hiperparámetros", _params(cm["hyperparameters"])],
        ["Features", ", ".join(cm["features"])],
        ["MAE CV (media ± desv.)", f"{s['cv_mae']['mean']:.4f} ± {s['cv_mae']['std']:.4f}"],
        ["RMSE CV", f"{s['cv_rmse']['mean']:.4f} ± {s['cv_rmse']['std']:.4f}"],
        ["R² CV", f"{s['cv_r2']['mean']:.4f} ± {s['cv_r2']['std']:.4f}"],
        ["MAE CV Dummy (mediana)", f"{s['baseline']['cv_mae']['mean']:.4f} ± {s['baseline']['cv_mae']['std']:.4f}"],
        ["MAE CV LinearRegression", f"{s['linear_regression_cv_mae']['mean']:.4f} ± {s['linear_regression_cv_mae']['std']:.4f}"],
        ["MAE CV mejor GBR", f"{s['gbr_cv_mae']['mean']:.4f} ± {s['gbr_cv_mae']['std']:.4f}"],
        ["GBR supera a LR en CV", "sí" if s["gbr_beats_linear_regression_cv"] else "NO"],
        ["Cordura: MAE CV elegido ≤ Dummy", "sí" if s["sanity_chosen_cv_mae_le_dummy"] else "NO (FALLA)"],
        ["Elegido − Dummy, MAE CV por fold (media ± desv.)",
         f"{s['chosen_vs_dummy_cv']['mean']:.4f} ± {s['chosen_vs_dummy_cv']['std']:.4f}; gana "
         f"{s['chosen_vs_dummy_cv']['folds_chosen_better']} de {len(s['chosen_vs_dummy_cv']['mae_diff_chosen_minus_dummy_per_fold'])} folds"],
        ["Elegido − Dummy, RMSE CV medio", f"{s['chosen_vs_dummy_cv']['rmse_chosen_minus_dummy_mean']:.4f}"],
        ["Test MAE crudo / recortado", f"{s['test_raw']['mae']:.4f} / {s['test_clipped']['mae']:.4f}"],
        ["Test RMSE crudo / recortado", f"{s['test_raw']['rmse']:.4f} / {s['test_clipped']['rmse']:.4f}"],
        ["Test R² crudo / recortado", f"{s['test_raw']['r2']:.4f} / {s['test_clipped']['r2']:.4f}"],
        ["Test MedAE crudo / recortado", f"{s['test_raw']['medae']:.4f} / {s['test_clipped']['medae']:.4f}"],
        ["Test MAE Dummy (recortado)", f"{s['baseline']['test_clipped']['mae']:.4f}"],
        ["ranking_percentile", "se usa (A)" if s["ranking_percentile_decision"]["uses_ranking_percentile"]
         else "excluida (B)"],
    ]))
    add("")
    add(f"**Decisión sobre `ranking_percentile`:** {s['ranking_percentile_decision']['reason']}")
    add("")
    add(f"**Cola alta:** {s['high_tail_underestimation']}")
    add("")

    # Configuración
    c = r["config"]
    add("## Configuración")
    add("")
    add(f"- Validación: {c['cv']}. Métrica de selección: {c['selection_metric']}. Semilla {c['seed']}.")
    add(f"- Grid de GBR ({c['gbr_grid_size']} combinaciones): "
        + "; ".join(f"`{k}` ∈ {v}" for k, v in c["gbr_grid"].items()) + ".")
    add(f"- Ajustes en CV: {c['total_cv_fits']} (sin contar importancias ni los tramos por `loss`).")
    add(f"- Nota sobre `absolute_error`: {c['absolute_error_note']}")
    add(f"- Configuraciones degeneradas: {c['degenerate_rule']}")
    for v, by_loss in c["degenerate_configs_by_variant"].items():
        add(f"  - Variante {v}, configuraciones degeneradas por `loss`: "
            + ", ".join(f"{k}={n}" for k, n in by_loss.items()) + ".")
    add("")
    add("### Particiones (iguales para todos los modelos y variantes)")
    add("")
    add(markdown_table(
        ["Fold", "Filas train", "Filas val", "Estud. train", "Estud. val", "Compartidos", "Val con y≥6"],
        [[f["fold"], f["n_train_rows"], f["n_val_rows"], f["n_train_students"], f["n_val_students"],
          f["shared_students"], f["val_rows_target_ge_6"]] for f in r["cv"]["splits"]],
    ))
    add("")

    # CV por variante
    add("## Validación cruzada por modelo y variante")
    add("")
    rows = []
    for v, vr in r["cv"]["variants"].items():
        for algo in ("dummy_median", "linear_regression", "gradient_boosting_regressor"):
            cv = vr[algo]["cv"]
            rows.append([v, algo, *[_pm(cv["mean"], cv["std"], k) for k, _ in METRIC_LABELS],
                         _pm(cv["mean"], cv["std"], "mae_clipped")])
    add(markdown_table(["Var.", "Modelo", *[lab for _, lab in METRIC_LABELS], "MAE recortado"], rows))
    add("")
    for v, vr in r["cv"]["variants"].items():
        g = vr["gradient_boosting_regressor"]
        add(f"### Variante {v}: {vr['description']}")
        add("")
        add(f"Mejor GBR no degenerado: {_params(g['params'])} ({g['n_degenerate_configs']} de "
            f"{len(g['grid_results'])} configuraciones degeneradas).")
        bo = g["best_overall_including_degenerate"]
        add(f"Mejor del grid incluyendo degeneradas: {_params(bo['params'])}, MAE {bo['cv_mean']['mae']:.4f}, "
            f"degenerada = {bo['degenerate']}.")
        add("")
        add("Mejor configuración por `loss`:")
        add("")
        add(markdown_table(["loss", "Hiperparámetros", "MAE CV", "RMSE CV", "R² CV", "Degenerada"], [
            [loss, _params(e["params"]), _pm(e["cv_mean"], e["cv_std"], "mae"),
             _pm(e["cv_mean"], e["cv_std"], "rmse"), _pm(e["cv_mean"], e["cv_std"], "r2"),
             f"{'sí' if e['degenerate'] else 'no'} ({e['n_degenerate_with_this_loss']} degeneradas con este loss)"]
            for loss, e in g["best_by_loss"].items()
        ]))
        add("")
        add("Sesgo fuera de fold (CV sobre train, predicción recortada) por tramo del objetivo:")
        add("")
        bias_rows = []
        for name, segs in [*vr["oof_bias_by_target_bin"].items(),
                           *((f"GBR mejor loss={k}", v2) for k, v2 in vr["oof_bias_by_target_bin_best_gbr_per_loss"].items())]:
            bias_rows.append([name, *[f"n={segs[b]['n']}: MAE {_f(segs[b]['mae'], 3)}, sesgo {_f(segs[b]['bias'], 3)}"
                                      for b in ("1-2", "3-5", "6-10")]])
        add(markdown_table(["Modelo", "1–2", "3–5", "6–10"], bias_rows))
        add("")
        add("Top 10 del grid por MAE en CV:")
        add("")
        top = [g["grid_results"][i] for i in g["grid_rank_by_mae"][:10]]
        add(markdown_table(["Hiperparámetros", "MAE", "RMSE", "R²", "MedAE", "Degen."], [
            [_params(e["params"]), *[_pm(e["cv"]["mean"], e["cv"]["std"], k) for k in ("mae", "rmse", "r2", "medae")],
             "sí" if e["cv"]["degenerate"] else "no"]
            for e in top
        ]))
        add("")

    # A/B
    d = r["ranking_percentile_comparison"]
    pb = d["paired_best_models"]
    add("## Comparación A/B de `ranking_percentile` (pareada por fold)")
    add("")
    add(f"Regla: {d['rule']}")
    add("")
    add(f"Mejor de A: `{d['best_A']['algorithm_id']}` ({_params(d['best_A']['params'])}), MAE {d['best_A']['cv_mae_mean']:.4f}. "
        f"Mejor de B: `{d['best_B']['algorithm_id']}` ({_params(d['best_B']['params'])}), MAE {d['best_B']['cv_mae_mean']:.4f}.")
    add("")
    add(markdown_table(["Fold", "MAE A", "MAE B", "A − B"], [
        [i, _f(a), _f(b), _f(df)] for i, (a, b, df) in
        enumerate(zip(pb["mae_A_per_fold"], pb["mae_B_per_fold"], pb["diff_A_minus_B_per_fold"]))
    ]))
    add("")
    add(f"Diferencia media A − B: {pb['diff_mean']:.4f} (desv. {pb['diff_std']:.4f}); A gana {pb['folds_A_better']} folds, "
        f"B gana {pb['folds_B_better']}. Mejora relativa de A: {d['relative_gain_A_over_B']:.2%}. "
        f"Criterios: ≥1 desv. = {d['criteria']['gain_ge_1_std']}, ≥2 % = {d['criteria']['relative_gain_ge_2pct']}.")
    add("")
    add(f"**Decisión: variante {d['chosen_variant']}.** {d['reason']}")
    add("")
    add("Por algoritmo (mismo algoritmo en A y B):")
    add("")
    add(markdown_table(["Modelo", "Media A − B", "Desv.", "Folds A mejor", "Folds B mejor"], [
        [a, _f(p["diff_mean"]), _f(p["diff_std"]), p["folds_A_better"], p["folds_B_better"]]
        for a, p in d["paired_by_algorithm"].items()
    ]))
    add("")
    add("Control con los mismos hiperparámetros de GBR en A y B (no interviene en la decisión):")
    add("")
    add(markdown_table(["Hiperparámetros", "Media A − B", "Desv.", "Folds A mejor", "Folds B mejor"], [
        [f"{k}: {_params(p['params'])}", _f(p["diff_mean"]), _f(p["diff_std"]), p["folds_A_better"],
         p["folds_B_better"]] for k, p in d["gbr_same_hyperparameters_check"].items()
    ]))
    add("")
    add("Importancia por permutación fuera de muestra (CV, validación de cada fold; aumento de MAE):")
    add("")
    for v, entries in r["cv"]["permutation_importance_cv"].items():
        for algo, pi in entries.items():
            add(f"- Variante {v}, {algo}: " + ", ".join(
                f"`{f}` {pi['mean_over_folds'][f]:.4f} ± {pi['std_over_folds'][f]:.4f}" for f in pi["ranking"]))
    add("")

    # Test
    t = r["test"]
    add("## Evaluación final en test (única, tras la selección)")
    add("")
    add(f"{t['n_rows']} filas, {t['n_students']} estudiantes.")
    add("")
    ch = t["chosen"]["metrics"]
    add(markdown_table(["Predicción", *[lab for _, lab in METRIC_LABELS]], [
        ["Cruda", *[_f(ch["raw"][k]) for k, _ in METRIC_LABELS]],
        ["Recortada [1, 10]", *[_f(ch["clipped"][k]) for k, _ in METRIC_LABELS]],
    ]))
    add("")
    add(f"Predicciones recortadas: {ch['n_predictions_clipped']} de {t['n_rows']}; rango crudo "
        f"[{ch['raw_prediction_range'][0]:.4f}, {ch['raw_prediction_range'][1]:.4f}].")
    add("")
    add("### Comparación de modelos en test (descriptiva)")
    add("")
    rows = []
    for v, algos in t["comparison"].items():
        for algo, m in algos.items():
            rows.append([v, algo, *[f"{m['raw'][k]:.4f} / {m['clipped'][k]:.4f}" for k, _ in METRIC_LABELS]])
    add(markdown_table(["Var.", "Modelo", *[f"{lab} crudo / recort." for _, lab in METRIC_LABELS]], rows))
    add("")
    add("### Real frente a predicho (recortado)")
    add("")
    add(markdown_table(["Real", "n", "Media pred.", "Desv. pred.", "Mín.", "Máx.", "Media cruda"], [
        [k, v["n"], _f(v["pred_mean"], 3), _f(v["pred_std"], 3), _f(v["pred_min"], 3), _f(v["pred_max"], 3),
         _f(v["raw_mean"], 3)] for k, v in t["actual_vs_predicted"].items()
    ]))
    add("")
    add("Muestra de filas:")
    add("")
    add(markdown_table(["student_id", "session_id", "perfil", "dific.", "real", "crudo", "recortado"], [
        [x["student_id"], x["session_id"], x["profile"], x["difficulty"], x["real"], _f(x["raw_prediction"], 3),
         _f(x["predicted"], 3)] for x in t["sample_rows"]
    ]))
    add("")
    res = t["residuals"]
    add("### Residuos (predicho recortado − real)")
    add("")
    add(f"Media {res['mean']:.4f}, desv. {res['std']:.4f}, mín. {res['min']:.4f}, máx. {res['max']:.4f}.")
    add("")
    add(markdown_table(["Percentil", *res["percentiles"].keys()], [["Error", *[_f(v, 3) for v in res["percentiles"].values()]]]))
    add("")
    add(markdown_table(["Intervalo", "n"], [[k, v] for k, v in res["histogram"].items()]))
    add("")
    add("### Errores por segmento (predicción recortada)")
    add("")
    for title, key in (("Perfil (solo análisis)", "by_profile"), ("Dificultad", "by_difficulty"),
                       ("Tramo del objetivo", "by_target_bin")):
        add(f"**{title}**")
        add("")
        add(markdown_table(["Segmento", "n", "Media real", "Media pred.", "MAE", "Sesgo", "% subestimado"], [
            [k, v["n"], _f(v.get("mean_true"), 3), _f(v.get("mean_pred"), 3), _f(v.get("mae"), 3),
             _f(v.get("bias"), 3), f"{v['share_underestimated']:.0%}" if v["n"] else "—"]
            for k, v in t["segments"][key].items()
        ]))
        add("")
    u = t["underestimation"]
    add("### Subestimación de la cola alta")
    add("")
    add(markdown_table(["Grupo", "n", "Media real", "Media pred.", "Sesgo", "% subestimado", "Pred. máx."], [
        [k, v["n"], _f(v["mean_true"], 3), _f(v["mean_pred"], 3), _f(v["bias"], 3),
         f"{v['share_underestimated']:.0%}" if v["n"] else "—", _f(v["max_pred"], 3)]
        for k, v in u.items() if isinstance(v, dict)
    ]))
    add("")
    add(f"**{u['verdict']}**")
    add("")
    imp = t["importances"]
    add("### Importancia de variables")
    add("")
    pt = imp["permutation_test"]
    add(f"Permutación sobre test ({pt['note']} {pt['n_repeats']} repeticiones, aumento de MAE):")
    add("")
    add(markdown_table(["Feature", "Media", "Desv."], [
        [f, _f(pt["mean"][f]), _f(pt["std"][f])] for f in sorted(pt["mean"], key=pt["mean"].get, reverse=True)
    ]))
    add("")
    ig = imp["impurity_gbr"]
    add(f"Impureza del GBR ({ig['source']}). **Advertencia:** {ig['warning']}")
    add("")
    add(markdown_table(["Feature", "Importancia"], [
        [f, _f(v)] for f, v in sorted(ig["values"].items(), key=lambda kv: kv[1], reverse=True)
    ]))
    add("")
    if "linear_coefficients" in imp:
        lc = imp["linear_coefficients"]
        add(f"Coeficientes de LinearRegression ({lc['note']}), intercepto {lc['intercept']:.4f}:")
        add("")
        add(markdown_table(["Feature", "Coef."], [[f, _f(v)] for f, v in lc["values"].items()]))
        add("")

    add("## Tiempos")
    add("")
    for k, v in r["timing_seconds"].items():
        add(f"- {k}: {v:.1f} s")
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
