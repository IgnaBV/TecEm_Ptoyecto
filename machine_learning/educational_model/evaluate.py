"""Evaluación del motor educativo guardado (Fase 3).

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.educational_model.evaluate

Carga el artefacto con ``EducationalPredictor.from_files`` (verifica el SHA-256),
evalúa UNA vez sobre ``test.csv`` (métricas, reporte por clase, matriz de
confusión, comparación con Dummy y pares más confundidos) y evalúa la abstención
con ``ood_evaluation.csv`` y los ejemplos del enunciado. No elige nada: los
umbrales ya vienen en los metadatos. Con ``--write-report`` actualiza las
secciones de evaluación de ``reports/educational_training_report.{json,md}``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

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

from machine_learning.common.paths import (
    EDUCATIONAL_METADATA_FILE,
    EDUCATIONAL_MODEL_FILE,
    EDUCATIONAL_PROCESSED_DIR,
)
from machine_learning.educational_model.inference import EducationalPredictor

SEED = 42
ABSTENTION_DIR = Path(__file__).resolve().parent / "data" / "abstention"
OOD_CALIBRATION_FILE = ABSTENTION_DIR / "ood_calibration.csv"
OOD_EVALUATION_FILE = ABSTENTION_DIR / "ood_evaluation.csv"

# Ejemplos del enunciado (se reportan con su salida real; no se usan para elegir).
STATEMENT_EXAMPLES: tuple[str, ...] = (
    "¿Cómo hago una pizza?",
    "Reinicia mi computadora",
    "Quiero crear y eliminar una carpeta",
    "No quiero borrar este archivo",
    "",
    "asdkj!!@#",
)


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
        ]
        out.append({"true": t, "predicted": p, "count": int(n), "examples": examples})
    return out[:top]


def evaluate_classifier(predictor: EducationalPredictor, test_df: pd.DataFrame) -> dict[str, Any]:
    """Métricas del clasificador (argmax, sin abstención) sobre test."""
    classes = predictor.classes
    texts = test_df["text"].astype(str).tolist()
    y_true = test_df["intent"].astype(str).tolist()
    proba = predictor.pipeline.predict_proba(texts)
    y_pred = [classes[i] for i in proba.argmax(axis=1)]
    report = classification_report(y_true, y_pred, labels=classes, output_dict=True, zero_division=0)
    per_class = {
        c: {k: (float(v) if k != "support" else int(v)) for k, v in report[c].items()} for c in classes
    }
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    errors = [
        {"text": t, "true": a, "predicted": b} for t, a, b in zip(texts, y_true, y_pred) if a != b
    ]
    return {
        "metrics": classification_metrics(y_true, y_pred, classes),
        "per_class": per_class,
        "confusion_matrix": {"labels": classes, "matrix": cm.tolist(), "rows": "true", "columns": "predicted"},
        "most_confused_pairs": confusion_analysis(texts, y_true, y_pred, proba, classes),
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


def _abstention_row(predictor: EducationalPredictor, row: dict[str, Any]) -> dict[str, Any]:
    pred = predictor.predict(row["text"])
    return {
        "id": row.get("id"),
        "text": row["text"],
        "category": row.get("category"),
        "expected_reason": row.get("expected_reason"),
        "accepted": pred["accepted"],
        "abstention_reason": pred["abstention_reason"],
        "command": pred["command"],
        "confidence": pred["confidence"],
        "top_candidate": pred["candidates"][0]["intent"] if pred["candidates"] else None,
        "reason_match": pred["abstention_reason"] == row.get("expected_reason"),
    }


def evaluate_ood(predictor: EducationalPredictor, ood_df: pd.DataFrame) -> dict[str, Any]:
    """Abstención sobre un conjunto OOD (cualquier abstención cuenta como rechazo)."""
    df = ood_df.fillna({"text": ""})
    rows = [_abstention_row(predictor, r) for r in df.to_dict("records")]
    res = pd.DataFrame(rows)
    by_cat = {
        cat: {
            "n": int(len(g)),
            "abstention_rate": float((~g["accepted"]).mean()),
            "reason_match_rate": float(g["reason_match"].mean()),
        }
        for cat, g in res.groupby("category", sort=True)
    }
    negation = res[res["category"] == "negation"]
    return {
        "n": int(len(res)),
        "abstention_rate": float((~res["accepted"]).mean()),
        "reason_match_rate": float(res["reason_match"].mean()),
        "reasons": {str(k): int(v) for k, v in res["abstention_reason"].fillna("accepted").value_counts().sort_index().items()},
        "by_category": by_cat,
        "negation_recommends_rm": int((negation["command"] == "rm").sum()),
        "accepted_examples": [r for r in rows if r["accepted"]],
        "rows": rows,
    }


def evaluate_test_acceptance(predictor: EducationalPredictor, test_df: pd.DataFrame) -> dict[str, Any]:
    """DESCRIPTIVO: cuánto test en dominio acepta el servicio (no se usa para elegir umbrales)."""
    preds = [predictor.predict(t) for t in test_df["text"].astype(str)]
    accepted = [p["accepted"] for p in preds]
    correct = [p["accepted"] and p["intent"] == y for p, y in zip(preds, test_df["intent"])]
    n_acc = sum(accepted)
    return {
        "used_for_threshold_selection": False,
        "n": len(preds),
        "acceptance_rate": n_acc / len(preds),
        "accepted_and_correct_rate": sum(correct) / len(preds),
        "accuracy_among_accepted": (sum(correct) / n_acc) if n_acc else None,
        "reasons": dict(sorted(Counter(p["abstention_reason"] or "accepted" for p in preds).items())),
        "rejected": [
            {"text": p["text"], "true": y, "reason": p["abstention_reason"], "confidence": p["confidence"]}
            for p, y in zip(preds, test_df["intent"])
            if not p["accepted"]
        ],
    }


def evaluate_statement_examples(predictor: EducationalPredictor) -> list[dict[str, Any]]:
    return [predictor.predict(t) for t in STATEMENT_EXAMPLES]


def run_evaluation(
    predictor: EducationalPredictor,
    train_path: Path = EDUCATIONAL_PROCESSED_DIR / "train.csv",
    test_path: Path = EDUCATIONAL_PROCESSED_DIR / "test.csv",
    ood_eval_path: Path = OOD_EVALUATION_FILE,
) -> dict[str, Any]:
    train_df = pd.read_csv(train_path, encoding="utf-8")
    test_df = pd.read_csv(test_path, encoding="utf-8")
    ood_df = pd.read_csv(ood_eval_path, encoding="utf-8", keep_default_na=False)
    clf = evaluate_classifier(predictor, test_df)
    dummies = evaluate_dummies(train_df, test_df, predictor.classes)
    return {
        "test": clf,
        "test_baselines": dummies,
        "abstention_evaluation": {
            "ood_evaluation": evaluate_ood(predictor, ood_df),
            "statement_examples": evaluate_statement_examples(predictor),
            "test_acceptance_descriptive": evaluate_test_acceptance(predictor, test_df),
        },
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evalúa el motor educativo guardado.")
    parser.add_argument("--model", type=Path, default=EDUCATIONAL_MODEL_FILE)
    parser.add_argument("--metadata", type=Path, default=EDUCATIONAL_METADATA_FILE)
    parser.add_argument("--write-report", action="store_true", help="Actualiza las secciones de evaluación del reporte.")
    args = parser.parse_args(argv)
    predictor = EducationalPredictor.from_files(args.model, args.metadata)
    result = run_evaluation(predictor)
    m = result["test"]["metrics"]
    print(f"Modelo {predictor.metadata.get('name')} v{predictor.version} ({predictor.metadata['hyperparameters']})")
    print(
        "Test: " + ", ".join(f"{k}={m[k]:.4f}" for k in m if k != "n") + f" (n={m['n']})"
    )
    for name, b in result["test_baselines"].items():
        print(f"  {name}: accuracy={b['accuracy']:.4f} f1_macro={b['f1_macro']:.4f}")
    print("Pares más confundidos:")
    for pair in result["test"]["most_confused_pairs"]:
        print(f"  {pair['true']} -> {pair['predicted']} ({pair['count']}): " + " | ".join(e["text"] for e in pair["examples"]))
    ood = result["abstention_evaluation"]["ood_evaluation"]
    print(f"OOD evaluación: abstención={ood['abstention_rate']:.4f} razón esperada={ood['reason_match_rate']:.4f} n={ood['n']}")
    for cat, v in ood["by_category"].items():
        print(f"  {cat}: n={v['n']} abstención={v['abstention_rate']:.4f}")
    acc = result["abstention_evaluation"]["test_acceptance_descriptive"]
    print(f"Test (descriptivo): aceptación={acc['acceptance_rate']:.4f} aceptadas y correctas={acc['accepted_and_correct_rate']:.4f}")
    print("Ejemplos del enunciado:")
    for p in result["abstention_evaluation"]["statement_examples"]:
        print("  " + json.dumps({k: p[k] for k in ("text", "accepted", "abstention_reason", "command", "confidence")}, ensure_ascii=False))
    if args.write_report:
        from machine_learning.educational_model.train import update_report_evaluation

        update_report_evaluation(result)
        print("Reporte actualizado.")


if __name__ == "__main__":
    main()
