"""Evaluación del motor educativo guardado (Fase 3 / 3.1).

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.evaluate --version 2.0.0

Carga el artefacto archivado ``trained_models/versions/educational/<version>/`` con
``EducationalPredictor.from_files`` (verifica el SHA-256) y lo evalúa, sin elegir
nada (los umbrales vienen en los metadatos), sobre:

- ``test_v2``: ``data/processed/test.csv`` (test del dataset v2);
- ``independent_eval``: ``data/evaluation/independent_eval.csv`` (evaluación
  independiente congelada; SOLO la leen este módulo y ``compare.py``);
- ``test_v1``: ``data/v1/processed/test.csv`` (regresión histórica; inspeccionado en
  la Fase 2);
- ``ood_eval``: ``data/evaluation/ood_eval.csv`` (abstención por categoría y razón
  correcta según ``MANIFEST.json`` → ``category_reason_mapping``);
- ``ood_v1_evaluation``: ``data/abstention/ood_evaluation.csv`` (OOD histórico de la v1).

Para cada conjunto del dominio se distinguen dos cosas:

1. **Clasificador** (argmax, sin abstención): accuracy, F1… sobre TODAS las frases.
2. **Tutor** (con abstención): tasa de aceptación y de abstención, accuracy de las
   ACEPTADAS, tasa de aceptación de incorrectas (aceptadas incorrectas / total) y
   precision/recall/F1 por intent tras la abstención (una abstención cuenta como
   "sin predicción": baja el recall, no la precision).

Escribe ``reports/versions/educational/<version>/educational_evaluation_report.{json,md}``
y añade un resumen (``summary.evaluation``) al reporte de entrenamiento de esa
versión. Nunca escribe en la raíz de ``reports/``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)

from machine_learning.common.model_versions import model_paths, report_dir
from machine_learning.common.paths import (
    EDUCATIONAL_ABSTENTION_DIR,
    EDUCATIONAL_EVALUATION_DIR,
    EDUCATIONAL_PROCESSED_DIR,
    EDUCATIONAL_V1_DATA_DIR,
)
from machine_learning.common.reporting import _to_builtin, markdown_table, write_json, write_markdown
from machine_learning.educational_model.inference import EducationalPredictor

SEED = 42
ENGINE = "educational"
DEFAULT_VERSION = "2.0.0"
ABSTENTION_DIR = EDUCATIONAL_ABSTENTION_DIR
OOD_CALIBRATION_FILE = ABSTENTION_DIR / "ood_calibration.csv"  # v1
OOD_EVALUATION_FILE = ABSTENTION_DIR / "ood_evaluation.csv"  # v1 (histórico)
OOD_CALIBRATION_V2_FILE = ABSTENTION_DIR / "ood_calibration_v2.csv"
EVALUATION_REPORT_NAME = "educational_evaluation_report"
TRAINING_REPORT_NAME = "educational_training_report"

# Pares de intents que la v1 confundía (contrato §2.3, análisis obligatorio).
CRITICAL_PAIRS: tuple[tuple[str, str], ...] = (
    ("crear_directorio", "cambiar_directorio"),
    ("mover_archivo", "copiar_archivo"),
    ("listar_archivos", "leer_archivo"),
    ("eliminar_archivo", "mover_archivo"),
)

# Mapeo categoría -> razones aceptadas para conjuntos OOD SIN manifiesto (p. ej. la
# calibración v2). Para ood_eval se usa SIEMPRE el de MANIFEST.json.
DEFAULT_CATEGORY_REASONS: dict[str, dict[str, Any]] = {
    "out_of_domain": {"expected": "out_of_scope", "accepted": ["out_of_scope", "low_confidence", "ambiguous"]},
    "unsupported": {"expected": "out_of_scope", "accepted": ["out_of_scope", "low_confidence", "ambiguous"]},
    "negative": {"expected": "out_of_scope", "accepted": ["out_of_scope"]},
    "ambiguous": {"expected": "ambiguous", "accepted": ["ambiguous", "low_confidence", "out_of_scope"]},
    "multi_intent": {"expected": "ambiguous", "accepted": ["ambiguous"]},
    "invalid": {"expected": "invalid_input", "accepted": ["invalid_input", "empty_input"]},
}

# Ejemplos del enunciado (se reportan con su salida real; no se usan para elegir).
STATEMENT_EXAMPLES: tuple[str, ...] = (
    "¿Cómo hago una pizza?",
    "Reinicia mi computadora",
    "Quiero crear y eliminar una carpeta",
    "No quiero borrar este archivo",
    "",
    "asdkj!!@#",
)


def default_sets() -> dict[str, Path]:
    """Conjuntos de la evaluación final (los de ``data/evaluation`` solo se leen aquí y en compare)."""
    return {
        "test_v2": EDUCATIONAL_PROCESSED_DIR / "test.csv",
        "independent_eval": EDUCATIONAL_EVALUATION_DIR / "independent_eval.csv",
        "test_v1": EDUCATIONAL_V1_DATA_DIR / "processed" / "test.csv",
        "ood_eval": EDUCATIONAL_EVALUATION_DIR / "ood_eval.csv",
        "ood_v1_evaluation": OOD_EVALUATION_FILE,
    }


IN_DOMAIN_SETS = ("test_v2", "independent_eval", "test_v1")
OOD_SETS = ("ood_eval", "ood_v1_evaluation")


def load_manifest_mapping(eval_dir: Path = EDUCATIONAL_EVALUATION_DIR) -> dict[str, dict[str, Any]]:
    data = json.loads((eval_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    return data["category_reason_mapping"]


# ---------------------------------------------------------------------------
# Métricas del clasificador (sin abstención)
# ---------------------------------------------------------------------------


def classification_metrics(y_true: Any, y_pred: Any, labels: list[str]) -> dict[str, Any]:
    """accuracy, balanced_accuracy y precision/recall/f1 macro y weighted."""
    out: dict[str, Any] = {
        "n": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
    }
    for avg in ("macro", "weighted"):
        p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, labels=labels, average=avg, zero_division=0)
        out[f"precision_{avg}"] = float(p)
        out[f"recall_{avg}"] = float(r)
        out[f"f1_{avg}"] = float(f)
    return out


def confusion_analysis(
    texts: list[str], y_true: list[str], y_pred: list[str], proba: np.ndarray, classes: list[str], top: int = 5
) -> list[dict[str, Any]]:
    """Pares (real -> predicho) más frecuentes entre los errores, con ejemplos."""
    pairs = Counter((t, p) for t, p in zip(y_true, y_pred) if t != p)
    out = []
    for (t, p), n in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0])):
        examples = [
            {
                "text": texts[i],
                "true": t,
                "predicted": p,
                "p_predicted": round(float(proba[i][classes.index(p)]), 4),
                "p_true": round(float(proba[i][classes.index(t)]), 4),
            }
            for i in range(len(texts))
            if y_true[i] == t and y_pred[i] == p
        ][:3]
        out.append({"true": t, "predicted": p, "count": int(n), "examples": examples})
    return out[:top]


def critical_pair_confusions(y_true: Iterable[str], y_pred: Iterable[str | None]) -> list[dict[str, Any]]:
    """Confusiones en ambos sentidos de los pares críticos (``None`` = abstención, no cuenta)."""
    pairs = Counter((t, p) for t, p in zip(y_true, y_pred) if p is not None and t != p)
    return [
        {"pair": f"{a} / {b}", "a": a, "b": b, "a_to_b": int(pairs.get((a, b), 0)), "b_to_a": int(pairs.get((b, a), 0))}
        for a, b in CRITICAL_PAIRS
    ]


def evaluate_classifier(predictor: EducationalPredictor, test_df: pd.DataFrame) -> dict[str, Any]:
    """Métricas del clasificador (argmax, sin abstención)."""
    classes = predictor.classes
    texts = test_df["text"].astype(str).tolist()
    y_true = test_df["intent"].astype(str).tolist()
    proba = predictor.pipeline.predict_proba(texts)
    y_pred = [classes[i] for i in proba.argmax(axis=1)]
    report = classification_report(y_true, y_pred, labels=classes, output_dict=True, zero_division=0)
    per_class = {c: {k: (float(v) if k != "support" else int(v)) for k, v in report[c].items()} for c in classes}
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    errors = [{"text": t, "true": a, "predicted": b} for t, a, b in zip(texts, y_true, y_pred) if a != b]
    return {
        "metrics": classification_metrics(y_true, y_pred, classes),
        "per_class": per_class,
        "confusion_matrix": {"labels": classes, "matrix": cm.tolist(), "rows": "true", "columns": "predicted"},
        "most_confused_pairs": confusion_analysis(texts, y_true, y_pred, proba, classes),
        "critical_pairs": critical_pair_confusions(y_true, y_pred),
        "misclassified": errors,
        "n_errors": len(errors),
    }


def evaluate_dummies(train_df: pd.DataFrame, test_df: pd.DataFrame, labels: list[str]) -> dict[str, Any]:
    """Baselines ``DummyClassifier`` ajustados en train y medidos en test."""
    out = {}
    x_train = np.zeros((len(train_df), 1))
    x_test = np.zeros((len(test_df), 1))
    for strategy in ("most_frequent", "stratified"):
        dummy = DummyClassifier(strategy=strategy, random_state=SEED).fit(x_train, train_df["intent"])
        out[f"dummy_{strategy}"] = classification_metrics(test_df["intent"], dummy.predict(x_test), labels)
    return out


# ---------------------------------------------------------------------------
# Métricas del tutor (con abstención)
# ---------------------------------------------------------------------------


def acceptance_metrics(y_true: list[str], preds: list[dict[str, Any]], classes: list[str]) -> dict[str, Any]:
    """Métricas tras la abstención. ``preds`` son salidas de ``EducationalPredictor.predict``."""
    n = len(preds)
    accepted = np.array([p["accepted"] for p in preds], dtype=bool)
    pred_intent = [p["intent"] if p["accepted"] else None for p in preds]
    correct = np.array([pi == t for pi, t in zip(pred_intent, y_true)], dtype=bool)
    n_acc = int(accepted.sum())
    per_intent: dict[str, Any] = {}
    f1s = []
    for c in classes:
        support = sum(t == c for t in y_true)
        predicted_c = sum(pi == c for pi in pred_intent)
        tp = sum(pi == c and t == c for pi, t in zip(pred_intent, y_true))
        prec = tp / predicted_c if predicted_c else 0.0
        rec = tp / support if support else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        f1s.append(f1)
        per_intent[c] = {
            "support": int(support),
            "accepted": int(sum(a and t == c for a, t in zip(accepted, y_true))),
            "abstained": int(sum((not a) and t == c for a, t in zip(accepted, y_true))),
            "predicted_accepted": int(predicted_c),
            "precision": float(prec),
            "recall": float(rec),
            "f1": float(f1),
        }
    return {
        "n": n,
        "accepted": n_acc,
        "acceptance_rate": n_acc / n if n else None,
        "abstention_rate": 1 - n_acc / n if n else None,
        "accepted_accuracy": float(correct[accepted].mean()) if n_acc else None,
        "correct_acceptance_rate": float(correct.sum() / n) if n else None,
        "wrong_acceptance_rate": float((accepted & ~correct).sum() / n) if n else None,
        "wrong_accepted": int((accepted & ~correct).sum()),
        "f1_macro_after_abstention": float(np.mean(f1s)),
        "reasons": dict(sorted(Counter(p["abstention_reason"] or "accepted" for p in preds).items())),
        "per_intent_after_abstention": per_intent,
        "critical_pairs_accepted": critical_pair_confusions(y_true, pred_intent),
        "accepted_errors": [
            {"text": p["text"], "true": t, "predicted": p["intent"], "confidence": p["confidence"]}
            for p, t in zip(preds, y_true)
            if p["accepted"] and p["intent"] != t
        ],
    }


def evaluate_in_domain(
    predictor: EducationalPredictor, df: pd.DataFrame, train_df: pd.DataFrame | None = None
) -> dict[str, Any]:
    """Clasificador (argmax) + tutor (con abstención) sobre un conjunto del dominio."""
    clf = evaluate_classifier(predictor, df)
    preds = [predictor.predict(t) for t in df["text"].astype(str)]
    out = {
        "classifier": clf,
        "with_abstention": acceptance_metrics(df["intent"].astype(str).tolist(), preds, predictor.classes),
    }
    if train_df is not None:
        out["dummy_baselines"] = evaluate_dummies(train_df, df, predictor.classes)
    return out


def evaluate_ood_set(
    predictor: EducationalPredictor, ood_df: pd.DataFrame, mapping: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Abstención en un conjunto OOD: tasa por categoría y razón correcta según ``mapping``."""
    mapping = mapping or DEFAULT_CATEGORY_REASONS
    df = ood_df.fillna({"text": ""})
    rows = []
    for r in df.to_dict("records"):
        pred = predictor.predict(str(r["text"]))
        cat = r.get("category")
        rule = mapping.get(cat, {"expected": r.get("expected_reason"), "accepted": [r.get("expected_reason")]})
        rows.append(
            {
                "id": r.get("id"),
                "text": r["text"],
                "category": cat,
                "expected_reason": r.get("expected_reason"),
                "accepted": pred["accepted"],
                "abstention_reason": pred["abstention_reason"],
                "command": pred["command"],
                "confidence": pred["confidence"],
                "top_candidate": pred["candidates"][0]["intent"] if pred["candidates"] else None,
                "expected_reason_match": pred["abstention_reason"] == rule["expected"],
                "correct_reason": (not pred["accepted"]) and pred["abstention_reason"] in rule["accepted"],
            }
        )
    res = pd.DataFrame(rows)
    by_cat = {
        str(cat): {
            "n": int(len(g)),
            "abstention_rate": float((~g["accepted"]).mean()),
            "accepted": int(g["accepted"].sum()),
            "correct_reason_rate": float(g["correct_reason"].mean()),
            "expected_reason_rate": float(g["expected_reason_match"].mean()),
            "accepted_reasons": mapping.get(cat, {}).get("accepted"),
        }
        for cat, g in res.groupby("category", sort=True)
    }
    negative = res[res["category"].isin(["negative", "negation"])]
    return {
        "n": int(len(res)),
        "abstention_rate": float((~res["accepted"]).mean()),
        "acceptance_rate": float(res["accepted"].mean()),
        "accepted": int(res["accepted"].sum()),
        "correct_reason_rate": float(res["correct_reason"].mean()),
        "expected_reason_rate": float(res["expected_reason_match"].mean()),
        "reasons": {str(k): int(v) for k, v in res["abstention_reason"].fillna("accepted").value_counts().sort_index().items()},
        "by_category": by_cat,
        "negative_recommends_rm": int((negative["command"] == "rm").sum()),
        "accepted_examples": [r for r in rows if r["accepted"]],
        "rows": rows,
    }


# Compatibilidad (Fase 3): misma salida que antes para quien la use.
def evaluate_ood(predictor: EducationalPredictor, ood_df: pd.DataFrame) -> dict[str, Any]:
    out = evaluate_ood_set(predictor, ood_df)
    out["reason_match_rate"] = out["expected_reason_rate"]
    return out


def evaluate_statement_examples(predictor: EducationalPredictor) -> list[dict[str, Any]]:
    return [predictor.predict(t) for t in STATEMENT_EXAMPLES]


def run_evaluation(
    predictor: EducationalPredictor,
    sets: dict[str, Path] | None = None,
    train_path: Path = EDUCATIONAL_PROCESSED_DIR / "train.csv",
    ood_mapping: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evalúa ``predictor`` en los conjuntos dados (por defecto ``default_sets()``)."""
    sets = default_sets() if sets is None else sets
    train_df = pd.read_csv(train_path, encoding="utf-8")
    out: dict[str, Any] = {"sets": {k: str(Path(v).name) for k, v in sets.items()}, "in_domain": {}, "ood": {}}
    for name, path in sets.items():
        if not Path(path).is_file():
            out.setdefault("missing", []).append(name)
            continue
        if name in OOD_SETS or name.startswith("ood"):
            df = pd.read_csv(path, encoding="utf-8", keep_default_na=False)
            mapping = ood_mapping if (name == "ood_eval" and ood_mapping is not None) else None
            if name == "ood_eval" and mapping is None:
                mapping = load_manifest_mapping(Path(path).parent)
            out["ood"][name] = evaluate_ood_set(predictor, df, mapping)
        else:
            df = pd.read_csv(path, encoding="utf-8")
            out["in_domain"][name] = evaluate_in_domain(predictor, df, train_df)
    out["statement_examples"] = evaluate_statement_examples(predictor)
    return _to_builtin(out)


# ---------------------------------------------------------------------------
# Reporte
# ---------------------------------------------------------------------------


def _f(x: Any) -> str:
    return "—" if x is None else f"{x:.4f}"


def summarize(evaluation: dict[str, Any]) -> dict[str, Any]:
    """Resumen compacto por conjunto (para el reporte de entrenamiento y la comparación)."""
    out: dict[str, Any] = {}
    for name, ev in evaluation["in_domain"].items():
        m, a = ev["classifier"]["metrics"], ev["with_abstention"]
        out[name] = {
            "n": m["n"],
            "classifier_accuracy": m["accuracy"],
            "classifier_f1_macro": m["f1_macro"],
            "acceptance_rate": a["acceptance_rate"],
            "abstention_rate": a["abstention_rate"],
            "accepted_accuracy": a["accepted_accuracy"],
            "wrong_acceptance_rate": a["wrong_acceptance_rate"],
            "f1_macro_after_abstention": a["f1_macro_after_abstention"],
        }
    for name, ev in evaluation["ood"].items():
        out[name] = {
            "n": ev["n"],
            "abstention_rate": ev["abstention_rate"],
            "acceptance_rate": ev["acceptance_rate"],
            "correct_reason_rate": ev["correct_reason_rate"],
            "by_category_abstention": {c: v["abstention_rate"] for c, v in ev["by_category"].items()},
        }
    return out


def render_in_domain_table(summary: dict[str, Any], names: Iterable[str]) -> str:
    return markdown_table(
        ["Conjunto", "n", "Accuracy clasif.", "F1 macro clasif.", "Aceptación", "Abstención", "Accuracy aceptadas",
         "Aceptadas incorrectas / total", "F1 macro tras abstención"],
        [
            [k, summary[k]["n"], _f(summary[k]["classifier_accuracy"]), _f(summary[k]["classifier_f1_macro"]),
             _f(summary[k]["acceptance_rate"]), _f(summary[k]["abstention_rate"]), _f(summary[k]["accepted_accuracy"]),
             _f(summary[k]["wrong_acceptance_rate"]), _f(summary[k]["f1_macro_after_abstention"])]
            for k in names
            if k in summary
        ],
    )


def render_markdown(evaluation: dict[str, Any], meta: dict[str, Any]) -> str:
    s = summarize(evaluation)
    lines = [
        f"# Evaluación del motor educativo v{meta.get('version')}",
        "",
        f"Artefacto `{meta.get('artifact', {}).get('file')}` (SHA-256 `{meta.get('artifact', {}).get('sha256', '')[:16]}…`), "
        f"entrenado {meta.get('trained_at')}. Solo datos medidos; los umbrales vienen de los metadatos.",
        "",
        "> **Clasificador** = argmax sobre todas las frases (sin abstención). **Tutor** = lo que acepta el servicio: "
        "la accuracy de aceptadas se calcula solo sobre las frases aceptadas; «aceptadas incorrectas / total» es la "
        "fracción de TODAS las frases en las que el tutor recomienda un comando equivocado.",
        "",
        "## Conjuntos del dominio",
        "",
        render_in_domain_table(s, IN_DOMAIN_SETS),
        "",
        "Notas: `test_v1` es el test de la v1, inspeccionado en la Fase 2 (regresión histórica). `independent_eval` es "
        "la evaluación independiente congelada (redactada a ciegas, mismo tipo de autor que el dataset).",
        "",
    ]
    for name in IN_DOMAIN_SETS:
        if name not in evaluation["in_domain"]:
            continue
        ev = evaluation["in_domain"][name]
        a = ev["with_abstention"]
        lines += [
            f"### {name}",
            "",
            "Baselines Dummy (clasificador): " + ", ".join(
                f"{k} F1 macro {_f(v['f1_macro'])}" for k, v in ev.get("dummy_baselines", {}).items()),
            "",
            markdown_table(
                ["Intent", "F1 clasif.", "Precision tras abst.", "Recall tras abst.", "F1 tras abst.", "Aceptadas", "Abstenciones", "Soporte"],
                [[c, _f(ev["classifier"]["per_class"][c]["f1-score"]), _f(v["precision"]), _f(v["recall"]), _f(v["f1"]),
                  v["accepted"], v["abstained"], v["support"]] for c, v in a["per_intent_after_abstention"].items()],
            ),
            "",
            "Pares críticos (a→b / b→a): clasificador " + "; ".join(
                f"{p['pair']} {p['a_to_b']}/{p['b_to_a']}" for p in ev["classifier"]["critical_pairs"]) +
            " — aceptadas " + "; ".join(f"{p['pair']} {p['a_to_b']}/{p['b_to_a']}" for p in a["critical_pairs_accepted"]),
            "",
            f"Razones: {a['reasons']}",
            "",
        ]
    lines += ["## Conjuntos OOD", ""]
    for name, ev in evaluation["ood"].items():
        lines += [
            f"### {name}",
            "",
            f"n={ev['n']}, abstención {_f(ev['abstention_rate'])}, razón correcta {_f(ev['correct_reason_rate'])}, "
            f"negativas que recomiendan `rm`: {ev['negative_recommends_rm']}",
            "",
            markdown_table(["Categoría", "n", "Abstención", "Aceptadas", "Razón correcta", "Razones aceptadas"],
                           [[c, v["n"], _f(v["abstention_rate"]), v["accepted"], _f(v["correct_reason_rate"]), v["accepted_reasons"]]
                            for c, v in ev["by_category"].items()]),
            "",
            "Aceptadas por error: " + ("; ".join(f"«{r['text']}» → `{r['command']}` ({r['confidence']})" for r in ev["accepted_examples"]) or "ninguna"),
            "",
        ]
    lines += [
        "## Ejemplos del enunciado",
        "",
        markdown_table(["Texto", "accepted", "abstention_reason", "command", "confidence"],
                       [[f"«{p['text']}»", p["accepted"], p["abstention_reason"], p["command"], p["confidence"]]
                        for p in evaluation["statement_examples"]]),
    ]
    return "\n".join(lines)


def write_evaluation_report(evaluation: dict[str, Any], meta: dict[str, Any], out_dir: Path) -> None:
    write_json(out_dir / f"{EVALUATION_REPORT_NAME}.json", {"summary": summarize(evaluation), "model": {
        "version": meta.get("version"), "artifact": meta.get("artifact"), "trained_at": meta.get("trained_at")}, **evaluation})
    write_markdown(out_dir / f"{EVALUATION_REPORT_NAME}.md", render_markdown(evaluation, meta))


def update_training_report(evaluation: dict[str, Any], out_dir: Path) -> bool:
    """Añade ``summary.evaluation`` al reporte de entrenamiento de la versión (si existe)."""
    path = out_dir / f"{TRAINING_REPORT_NAME}.json"
    if not path.is_file():
        return False
    report = json.loads(path.read_text(encoding="utf-8"))
    report.setdefault("summary", {})["evaluation"] = summarize(evaluation)
    report["final_evaluation_report"] = f"{EVALUATION_REPORT_NAME}.json"
    write_json(path, report)
    md = out_dir / f"{TRAINING_REPORT_NAME}.md"
    if md.is_file():
        text = md.read_text(encoding="utf-8").split("\n## Evaluación final")[0].rstrip()
        s = summarize(evaluation)
        extra = [
            "", "## Evaluación final (evaluate.py)", "",
            render_in_domain_table(s, IN_DOMAIN_SETS), "",
            *[f"- {k}: abstención {_f(v['abstention_rate'])}, razón correcta {_f(v['correct_reason_rate'])}"
              for k, v in s.items() if k in evaluation["ood"]],
            "", f"Detalle: `{EVALUATION_REPORT_NAME}.md`.",
        ]
        write_markdown(md, text + "\n" + "\n".join(extra))
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evalúa una versión archivada del motor educativo.")
    parser.add_argument("--version", default=DEFAULT_VERSION)
    parser.add_argument("--no-write", action="store_true", help="No escribe reportes.")
    args = parser.parse_args(argv)
    model_path, meta_path = model_paths(ENGINE, args.version)
    predictor = EducationalPredictor.from_files(model_path, meta_path)
    evaluation = run_evaluation(predictor)
    s = summarize(evaluation)
    print(f"Modelo {predictor.metadata.get('name')} v{predictor.version}: {predictor.metadata.get('algorithm')}")
    for name in IN_DOMAIN_SETS:
        if name in s:
            v = s[name]
            print(
                f"  {name} (n={v['n']}): clasificador acc={v['classifier_accuracy']:.4f} f1_macro={v['classifier_f1_macro']:.4f} | "
                f"tutor aceptación={v['acceptance_rate']:.4f} acc_aceptadas={_f(v['accepted_accuracy'])} "
                f"aceptadas_incorrectas/total={v['wrong_acceptance_rate']:.4f} f1_tras_abst={v['f1_macro_after_abstention']:.4f}"
            )
    for name in evaluation["ood"]:
        v = s[name]
        print(f"  {name} (n={v['n']}): abstención={v['abstention_rate']:.4f} razón correcta={v['correct_reason_rate']:.4f}")
        for c, r in evaluation["ood"][name]["by_category"].items():
            print(f"     {c}: n={r['n']} abstención={r['abstention_rate']:.4f} razón correcta={r['correct_reason_rate']:.4f}")
    if not args.no_write:
        out_dir = report_dir(ENGINE, args.version)
        write_evaluation_report(evaluation, predictor.metadata, out_dir)
        updated = update_training_report(evaluation, out_dir)
        print(f"Reporte de evaluación en {out_dir}" + (" (resumen añadido al reporte de entrenamiento)" if updated else ""))


if __name__ == "__main__":
    main()
