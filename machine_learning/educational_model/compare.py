"""Comparación v1 frente a v2 del motor educativo (``docs/CONTRACT_PHASE3_1.md`` §4 y §5).

Carga las dos versiones archivadas (``trained_models/versions/educational/<v>/``) con
``EducationalPredictor`` (verificación SHA-256) y las evalúa sobre los MISMOS
conjuntos: evaluación independiente, OOD de evaluación, test v1 y test v2. Cada
versión usa su propia abstención (la v1 sus umbrales y reglas v1; la v2 las suyas).

Advertencias que se escriben en el reporte:
- La v2 se entrenó con un dataset más amplio (946 frases de train frente a 192) y vio
  más datos; el test v2 y el dataset v2 no existían para la v1.
- El test v1 se inspeccionó en la Fase 2; es solo regresión histórica.
- Ambos datasets y la evaluación independiente los redactó el mismo tipo de autor (IA
  asistiendo al desarrollador): no son frases de estudiantes reales.

Determinista: sin marcas de tiempo; mismas entradas → mismo JSON y Markdown.
NO promueve: solo indica si la v2 cumple los criterios del §5.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.compare
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from machine_learning.common.artifacts import sha256_file
from machine_learning.common.model_versions import model_paths
from machine_learning.common.paths import COMPARISONS_DIR
from machine_learning.common.reporting import _to_builtin, markdown_table, write_json, write_markdown
from machine_learning.educational_model import evaluate as ev
from machine_learning.educational_model.inference import EducationalPredictor

ENGINE = "educational"
V1, V2 = "1.0.0", "2.0.0"
OUTPUT_NAME = "educational_v1_vs_v2"
SET_ORDER = ("independent_eval", "ood_eval", "test_v1", "test_v2")
WARNINGS = [
    "La v2 se entrenó con un dataset más amplio (dataset v2: 1.200 frases; 946 en train tras excluir casi-duplicados de la "
    "evaluación) frente a las 192 de train de la v1: vio más datos.",
    "El test v2 y el dataset v2 NO existían para la v1: en test_v2 la v1 se evalúa fuera de su distribución de redacción.",
    "El test v1 (48 frases) se inspeccionó parcialmente en la Fase 2: es solo un conjunto de regresión histórico. El dataset v2 "
    "no contiene frases ni casi-duplicados del test v1.",
    "La evaluación independiente (300 + 134 frases) se redactó a ciegas del dataset v2 pero por el mismo tipo de autor (IA): "
    "posible sesgo de estilo compartido. Ningún conjunto procede de estudiantes reales.",
    "Cada versión aplica su propia abstención (umbrales y reglas de sus metadatos).",
]


def default_sets() -> dict[str, Path]:
    allsets = ev.default_sets()
    return {k: allsets[k] for k in SET_ORDER}


def _load(version: str, models_dir: Path | None = None) -> tuple[EducationalPredictor, dict[str, Any]]:
    mp, md = model_paths(ENGINE, version) if models_dir is None else model_paths(ENGINE, version, models_dir)
    predictor = EducationalPredictor.from_files(mp, md)
    info = {
        "version": predictor.version,
        "algorithm": predictor.metadata.get("algorithm"),
        "hyperparameters": {k: predictor.metadata.get("hyperparameters", {}).get(k) for k in ("vectorizer", "normalizer", "C", "class_weight")},
        "abstention_thresholds": predictor.metadata["abstention"]["thresholds"],
        "rules_version": predictor.rules_version,
        "min_confidence_by_class": predictor.min_confidence_by_class,
        "sha256": sha256_file(mp),
        "trained_at": predictor.metadata.get("trained_at"),
    }
    return predictor, info


def _compact(evaluation: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, e in evaluation["in_domain"].items():
        a = e["with_abstention"]
        out[name] = {
            "classifier": e["classifier"]["metrics"],
            "classifier_critical_pairs": e["classifier"]["critical_pairs"],
            "with_abstention": {k: a[k] for k in (
                "n", "accepted", "acceptance_rate", "abstention_rate", "accepted_accuracy", "correct_acceptance_rate",
                "wrong_acceptance_rate", "wrong_accepted", "f1_macro_after_abstention", "reasons")},
            "per_intent_after_abstention": {c: {k: v[k] for k in ("precision", "recall", "f1", "abstained", "support")}
                                            for c, v in a["per_intent_after_abstention"].items()},
            "per_intent_classifier_f1": {c: v["f1-score"] for c, v in e["classifier"]["per_class"].items()},
            "accepted_critical_pairs": a["critical_pairs_accepted"],
        }
    for name, e in evaluation["ood"].items():
        out[name] = {k: e[k] for k in ("n", "abstention_rate", "acceptance_rate", "accepted", "correct_reason_rate", "expected_reason_rate", "reasons", "by_category", "negative_recommends_rm")}
        out[name]["accepted_examples"] = [{k: r[k] for k in ("category", "text", "command", "confidence")} for r in e["accepted_examples"]]
    return out


def promotion_criteria(results: dict[str, Any]) -> dict[str, Any]:
    """§5: v2 supera a v1 en F1 macro y en accuracy de aceptadas (evaluación independiente) sin aumentar la aceptación OOD."""
    i1, i2 = results[V1]["independent_eval"], results[V2]["independent_eval"]
    o1, o2 = results[V1]["ood_eval"], results[V2]["ood_eval"]
    f1 = (i1["classifier"]["f1_macro"], i2["classifier"]["f1_macro"])
    acc = (i1["with_abstention"]["accepted_accuracy"] or 0.0, i2["with_abstention"]["accepted_accuracy"] or 0.0)
    ood = (o1["acceptance_rate"], o2["acceptance_rate"])
    checks = {
        "independent_f1_macro_improves": {"v1": f1[0], "v2": f1[1], "met": f1[1] > f1[0]},
        "independent_accepted_accuracy_improves": {"v1": acc[0], "v2": acc[1], "met": acc[1] > acc[0]},
        "ood_eval_acceptance_not_increased": {"v1": ood[0], "v2": ood[1], "met": ood[1] <= ood[0]},
    }
    return {
        "rule": "docs/CONTRACT_PHASE3_1.md §5 (educativo): F1 macro y accuracy de aceptadas mayores en la evaluación independiente, "
        "sin aumentar la aceptación de frases OOD de evaluación.",
        "checks": checks,
        "v2_meets_criteria": all(c["met"] for c in checks.values()),
        "decision_note": "La decisión de promover la toma el responsable de la fase (manage_models promote); este script no promueve.",
    }


def compare(output_dir: Path = COMPARISONS_DIR, sets: dict[str, Path] | None = None, models_dir: Path | None = None) -> dict[str, Any]:
    sets = default_sets() if sets is None else sets
    results: dict[str, Any] = {}
    models: dict[str, Any] = {}
    for version in (V1, V2):
        predictor, info = _load(version, models_dir)
        models[version] = info
        results[version] = _compact(ev.run_evaluation(predictor, sets))
    report = _to_builtin(
        {
            "engine": ENGINE,
            "versions": [V1, V2],
            "models": models,
            "sets": {k: Path(v).name for k, v in sets.items()},
            "warnings": WARNINGS,
            "results": results,
            "promotion": promotion_criteria(results),
        }
    )
    if output_dir is not None:
        write_json(Path(output_dir) / f"{OUTPUT_NAME}.json", report)
        write_markdown(Path(output_dir) / f"{OUTPUT_NAME}.md", render_markdown(report))
    return report


def _f(x: Any) -> str:
    return "—" if x is None else f"{x:.4f}"


def render_markdown(report: dict[str, Any]) -> str:
    r = report["results"]
    lines = [
        "# Comparación del motor educativo: v1 frente a v2",
        "",
        "Generado por `python -m machine_learning.educational_model.compare` (determinista). Solo datos medidos.",
        "",
        "## Advertencias",
        "",
        *[f"- {w}" for w in report["warnings"]],
        "",
        "## Modelos",
        "",
        markdown_table(["Versión", "Algoritmo", "Hiperparámetros", "Umbrales", "Reglas", "SHA-256"],
                       [[v, m["algorithm"], m["hyperparameters"], m["abstention_thresholds"], m["rules_version"], m["sha256"][:16] + "…"]
                        for v, m in report["models"].items()]),
        "",
        "## Conjuntos del dominio",
        "",
        "> **Clasificador** = argmax sobre todas las frases. **Tutor** = con abstención: «Acc. aceptadas» solo sobre las aceptadas; "
        "«Incorrectas/total» = aceptadas con intent equivocado / todas las frases.",
        "",
        markdown_table(
            ["Conjunto", "Versión", "n", "Accuracy", "F1 macro", "Aceptación", "Abstención", "Acc. aceptadas", "Incorrectas/total", "F1 macro tras abst."],
            [
                [s, v, r[v][s]["classifier"]["n"], _f(r[v][s]["classifier"]["accuracy"]), _f(r[v][s]["classifier"]["f1_macro"]),
                 _f(r[v][s]["with_abstention"]["acceptance_rate"]), _f(r[v][s]["with_abstention"]["abstention_rate"]),
                 _f(r[v][s]["with_abstention"]["accepted_accuracy"]), _f(r[v][s]["with_abstention"]["wrong_acceptance_rate"]),
                 _f(r[v][s]["with_abstention"]["f1_macro_after_abstention"])]
                for s in ("independent_eval", "test_v1", "test_v2") if s in r[V1]
                for v in (V1, V2)
            ],
        ),
        "",
    ]
    if "independent_eval" in r[V1]:
        lines += [
            "### F1 por intent en la evaluación independiente",
            "",
            markdown_table(
                ["Intent", "v1 F1 clasif.", "v2 F1 clasif.", "v1 F1 tras abst.", "v2 F1 tras abst.", "v1 abst.", "v2 abst."],
                [[c, _f(r[V1]["independent_eval"]["per_intent_classifier_f1"][c]), _f(r[V2]["independent_eval"]["per_intent_classifier_f1"][c]),
                  _f(r[V1]["independent_eval"]["per_intent_after_abstention"][c]["f1"]), _f(r[V2]["independent_eval"]["per_intent_after_abstention"][c]["f1"]),
                  r[V1]["independent_eval"]["per_intent_after_abstention"][c]["abstained"], r[V2]["independent_eval"]["per_intent_after_abstention"][c]["abstained"]]
                 for c in r[V2]["independent_eval"]["per_intent_classifier_f1"]],
            ),
            "",
            "### Pares críticos (a→b / b→a)",
            "",
            markdown_table(
                ["Conjunto", "Versión", *[p["pair"] + " (clasif.)" for p in r[V2]["independent_eval"]["classifier_critical_pairs"]], "aceptadas"],
                [[s, v, *[f"{p['a_to_b']}/{p['b_to_a']}" for p in r[v][s]["classifier_critical_pairs"]],
                  "; ".join(f"{p['a_to_b']}/{p['b_to_a']}" for p in r[v][s]["accepted_critical_pairs"])]
                 for s in ("independent_eval", "test_v1", "test_v2") if s in r[V1] for v in (V1, V2)],
            ),
            "",
        ]
    if "ood_eval" in r[V1]:
        cats = list(r[V2]["ood_eval"]["by_category"])
        lines += [
            "## OOD de evaluación (abstención por categoría; razón correcta según MANIFEST)",
            "",
            markdown_table(
                ["Versión", "Abstención total", "Razón correcta", *[f"{c} (abst. / razón)" for c in cats], "Negativas → rm"],
                [[v, _f(r[v]["ood_eval"]["abstention_rate"]), _f(r[v]["ood_eval"]["correct_reason_rate"]),
                  *[f"{_f(r[v]['ood_eval']['by_category'][c]['abstention_rate'])} / {_f(r[v]['ood_eval']['by_category'][c]['correct_reason_rate'])}" for c in cats],
                  r[v]["ood_eval"]["negative_recommends_rm"]] for v in (V1, V2)],
            ),
            "",
        ]
        for v in (V1, V2):
            lines.append(f"- Aceptadas por error ({v}): " + ("; ".join(
                f"[{x['category']}] «{x['text']}» → `{x['command']}`" for x in r[v]["ood_eval"]["accepted_examples"]) or "ninguna"))
        lines.append("")
    p = report["promotion"]
    lines += [
        "## Criterios de promoción (§5)",
        "",
        p["rule"],
        "",
        markdown_table(["Criterio", "v1", "v2", "Cumple"],
                       [[k, _f(c["v1"]), _f(c["v2"]), "sí" if c["met"] else "no"] for k, c in p["checks"].items()]),
        "",
        f"**La v2 {'cumple' if p['v2_meets_criteria'] else 'NO cumple'} los criterios de promoción.** {p['decision_note']}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compara las versiones 1.0.0 y 2.0.0 del motor educativo.")
    parser.add_argument("--output-dir", type=Path, default=COMPARISONS_DIR)
    args = parser.parse_args(argv)
    report = compare(args.output_dir)
    r = report["results"]
    for s in ("independent_eval", "test_v1", "test_v2"):
        for v in (V1, V2):
            c, a = r[v][s]["classifier"], r[v][s]["with_abstention"]
            print(f"{s:17} v{v}: acc={c['accuracy']:.4f} f1={c['f1_macro']:.4f} | aceptación={a['acceptance_rate']:.4f} "
                  f"acc_aceptadas={_f(a['accepted_accuracy'])} incorrectas/total={a['wrong_acceptance_rate']:.4f}")
    for v in (V1, V2):
        o = r[v]["ood_eval"]
        print(f"ood_eval v{v}: abstención={o['abstention_rate']:.4f} razón correcta={o['correct_reason_rate']:.4f} "
              + " ".join(f"{c}={x['abstention_rate']:.3f}" for c, x in o["by_category"].items()))
    p = report["promotion"]
    print("Criterios §5:", {k: c["met"] for k, c in p["checks"].items()}, "=> v2 cumple:", p["v2_meets_criteria"])
    print(f"Reportes en {args.output_dir}")


if __name__ == "__main__":
    main()
