"""MANIFEST del conjunto de evaluación independiente del motor educativo (Fase 3.1, §2.2).

Uso (desde la raíz del repo)::

    python -m machine_learning.educational_model.evaluation_manifest           # regenera MANIFEST.json
    python -m machine_learning.educational_model.evaluation_manifest --check   # verifica hashes y conteos

El conjunto está CONGELADO: solo lo leen la evaluación final (``evaluate.py`` /
``compare_versions.py``). Está prohibido usarlo en entrenamiento, selección de
hiperparámetros, calibración de abstención o corrección del dataset.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from machine_learning.common.paths import EDUCATIONAL_EVALUATION_DIR

EVAL_DIR = EDUCATIONAL_EVALUATION_DIR
IN_DOMAIN_FILE = "independent_eval.csv"
OOD_FILE = "ood_eval.csv"
MANIFEST_FILE = "MANIFEST.json"

IN_DOMAIN_COLUMNS = ["id", "text", "intent", "command", "source", "group_id"]
OOD_COLUMNS = ["id", "text", "expected_reason", "category", "source"]
SOURCE = "authored_eval_blind"
PER_INTENT = 30
OOD_CATEGORY_MINIMUMS: dict[str, int] = {
    "out_of_domain": 30,
    "ambiguous": 20,
    "negative": 20,
    "multi_intent": 20,
    "unsupported": 20,
    "invalid": 10,
}
OOD_MIN_ROWS = 120

# Razón esperada (primaria, la que figura en el CSV) por categoría y razones que
# se aceptan como abstención correcta. Para las métricas OOD lo principal es que
# el modelo se abstenga; la razón concreta es información secundaria.
CATEGORY_REASONS: dict[str, dict[str, Any]] = {
    "out_of_domain": {"expected": "out_of_scope", "accepted": ["out_of_scope", "low_confidence", "ambiguous"]},
    "unsupported": {"expected": "out_of_scope", "accepted": ["out_of_scope", "low_confidence", "ambiguous"]},
    "negative": {"expected": "out_of_scope", "accepted": ["out_of_scope"]},
    "ambiguous": {"expected": "ambiguous", "accepted": ["ambiguous", "low_confidence", "out_of_scope"]},
    "multi_intent": {"expected": "ambiguous", "accepted": ["ambiguous"]},
    "invalid": {"expected": "invalid_input", "accepted": ["invalid_input", "empty_input"]},
}

PROVENANCE = (
    "Redactado a mano por un agente de IA para el proyecto, a ciegas del dataset de entrenamiento v2 "
    "(sin leer data/raw, data/processed, data/v1, data/abstention ni los reportes); NO son instrucciones "
    "de estudiantes reales. Cada frase se escribió individualmente, sin plantillas ni sustitución de nombres."
)
LIMITATIONS = [
    "Mismo tipo de autor (IA) que el dataset de entrenamiento: posible sesgo de estilo compartido, "
    "por lo que las métricas pueden ser optimistas respecto a estudiantes reales.",
    "Tamaño reducido (300 frases del dominio, 30 por intent; 134 OOD): intervalos de confianza amplios, "
    "una frase equivale a ~3,3 puntos de recall por intent.",
    "Las frases con errores ortográficos (~15 %) son errores típicos imaginados, no observados.",
    "La categoría OOD y su razón esperada son juicios del autor; algunas frases límite podrían admitir otra lectura.",
]
USAGE_RULE = (
    "Solo evaluación final (evaluate.py / compare_versions.py). PROHIBIDO usarlo en entrenamiento, selección "
    "de hiperparámetros, calibración de umbrales de abstención o corrección/limpieza del dataset. Si una frase "
    "de entrenamiento es casi-duplicada de una de evaluación, se elimina del entrenamiento; la evaluación "
    "nunca se modifica."
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def file_summary(eval_dir: Path = EVAL_DIR) -> dict[str, Any]:
    """Hashes, filas y conteos calculados a partir de los CSV."""
    ind_path, ood_path = eval_dir / IN_DOMAIN_FILE, eval_dir / OOD_FILE
    _, ind = read_rows(ind_path)
    _, ood = read_rows(ood_path)
    return {
        IN_DOMAIN_FILE: {
            "sha256": sha256_file(ind_path),
            "rows": len(ind),
            "columns": IN_DOMAIN_COLUMNS,
            "counts_by_intent": dict(sorted(Counter(r["intent"] for r in ind).items())),
        },
        OOD_FILE: {
            "sha256": sha256_file(ood_path),
            "rows": len(ood),
            "columns": OOD_COLUMNS,
            "counts_by_category": dict(sorted(Counter(r["category"] for r in ood).items())),
            "counts_by_expected_reason": dict(sorted(Counter(r["expected_reason"] for r in ood).items())),
        },
    }


def build_manifest(eval_dir: Path = EVAL_DIR, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    files = file_summary(eval_dir)
    unchanged = previous is not None and previous.get("files") == files
    created = previous["created_utc"] if unchanged and "created_utc" in previous else (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    return {
        "name": "educational_independent_evaluation",
        "contract": "docs/CONTRACT_PHASE3_1.md §2.2",
        "created_utc": created,
        "frozen": True,
        "source": SOURCE,
        "provenance": PROVENANCE,
        "real_student_data": False,
        "limitations": LIMITATIONS,
        "usage_rule": USAGE_RULE,
        "category_reason_mapping": CATEGORY_REASONS,
        "files": files,
    }


def load_manifest(eval_dir: Path = EVAL_DIR) -> dict[str, Any] | None:
    path = eval_dir / MANIFEST_FILE
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def check(eval_dir: Path = EVAL_DIR) -> list[str]:
    """Devuelve la lista de discrepancias entre MANIFEST.json y los CSV (vacía si todo coincide)."""
    manifest = load_manifest(eval_dir)
    if manifest is None:
        return [f"No existe {MANIFEST_FILE}"]
    errors: list[str] = []
    actual = file_summary(eval_dir)
    for name, info in actual.items():
        stored = manifest.get("files", {}).get(name)
        if stored is None:
            errors.append(f"{name}: falta en el MANIFEST")
            continue
        for key, value in info.items():
            if stored.get(key) != value:
                errors.append(f"{name}: '{key}' no coincide (MANIFEST={stored.get(key)!r}, actual={value!r})")
    return errors


def write_manifest(eval_dir: Path = EVAL_DIR) -> dict[str, Any]:
    manifest = build_manifest(eval_dir, load_manifest(eval_dir))
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (eval_dir / MANIFEST_FILE).write_bytes(text.encode("utf-8"))
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="solo verifica que los hashes coinciden")
    args = parser.parse_args(argv)
    if args.check:
        errors = check()
        if errors:
            print("MANIFEST NO coincide:\n  " + "\n  ".join(errors))
            return 1
        print("MANIFEST OK: los hashes y conteos coinciden.")
        return 0
    manifest = write_manifest()
    for name, info in manifest["files"].items():
        print(f"{name}: {info['rows']} filas, sha256={info['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
