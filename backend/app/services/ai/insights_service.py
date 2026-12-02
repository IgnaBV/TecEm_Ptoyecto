"""Datos para el Laboratorio IA (Fase 8, docs/CONTRACT_PHASE8.md §3).

- ``datasets_summary``: resumen de los datasets a partir de los reportes de calidad
  (``*_dataset_report.json``). Solo se copian campos agregados: nunca filas ni frases.
- ``adaptive_insights``: importancia de las features (permutacion en CV, del reporte de
  entrenamiento), distribucion de entrenamiento y compatibilidad de los datos reales
  (agregada: solo conteos, sin datos personales).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.services.lab.limits import utc_now
from app.services.progress import adaptive_features, compatibility
from app.services.progress.views import next_mission_id

EDUCATIONAL_DATASET_REPORT = "educational_dataset_report.json"
ADAPTIVE_DATASET_REPORT = "adaptive_dataset_report.json"
ADAPTIVE_TRAINING_REPORT = "adaptive_training_report.json"


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda _: None)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _educational(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if report is None:
        return None
    records = report.get("records") or {}
    lengths = (report.get("text_length_after_dedup") or {})
    by_intent = report.get("distribution_by_intent") or {}
    return {
        "version": report.get("dataset_version"),
        "records": records.get("after_dedup") or records.get("raw"),
        "train": records.get("train"),
        "test": records.get("test"),
        "intents": [
            {
                "intent": intent,
                "command": (report.get("intent_to_command") or {}).get(intent),
                "total": values.get("total"),
                "train": values.get("train"),
                "test": values.get("test"),
            }
            for intent, values in sorted(by_intent.items())
            if isinstance(values, dict)
        ],
        "words_mean": (lengths.get("words") or {}).get("mean"),
        "chars_mean": (lengths.get("chars") or {}).get("mean"),
        "source": report.get("distribution_by_source", {}).get("total"),
        "synthetic": False,
    }


def _adaptive(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if report is None:
        return None
    summary = report.get("summary") or {}
    split = report.get("split") or {}
    return {
        "version": report.get("dataset_version"),
        "records": summary.get("records"),
        "students": summary.get("students"),
        "train": (split.get("train") or {}).get("records"),
        "test": (split.get("test") or {}).get("records"),
        "target": report.get("target"),
        "target_distribution": summary.get("target_distribution") or {},
        "difficulty_distribution": summary.get("difficulty_distribution") or {},
        "features": report.get("features") or [],
        "synthetic": True,
        "warning": report.get("warning"),
    }


def datasets_summary(reports_dir: Path) -> dict[str, Any]:
    return {
        "educational": _educational(_read(reports_dir / EDUCATIONAL_DATASET_REPORT)),
        "adaptive": _adaptive(_read(reports_dir / ADAPTIVE_DATASET_REPORT)),
    }


def _importance(reports_dir: Path) -> dict[str, float]:
    report = _read(reports_dir / ADAPTIVE_TRAINING_REPORT) or {}
    perm = ((report.get("cv") or {}).get("permutation_importance_cv") or {}).get("mean_over_folds")
    if not isinstance(perm, dict):
        return {}
    return {str(name): float(value) for name, value in perm.items() if isinstance(value, (int, float))}


def real_data_compatibility(db: Session) -> dict[str, Any]:
    """Compara las features actuales de cada estudiante con la distribucion sintetica."""
    distribution = compatibility.training_distribution()
    user_ids = db.scalars(
        select(User.id).where(User.role == "STUDENT", User.status == "ACTIVE")
    ).all()
    now = utc_now()
    ready = 0
    out_counts = {name: 0 for name in compatibility.FEATURES}
    for user_id in user_ids:
        report = adaptive_features.compute_features(
            db, user_id, before=now, next_mission_id=next_mission_id(db, user_id)
        )
        if not report.ready:
            continue
        harmonized = compatibility.harmonize(report.features)
        if harmonized is None:
            continue
        ready += 1
        for check in compatibility.check_against_training(harmonized.features, distribution):
            if check.status == "out_of_distribution":
                out_counts[check.name] += 1
    return {
        "students": len(user_ids),
        "students_with_history": ready,
        "out_of_distribution": out_counts,
        "feature_status": dict(adaptive_features.COMPATIBILITY),
        "harmonization": [
            "missions_completed se reescala al temario sintético de 40 misiones conservando la fracción completada.",
            "progress_rate se interpreta como fracción del temario (0-1), igual que en el generador.",
            "accuracy, average_attempts, average_time_seconds y difficulty se recortan a los rangos del generador.",
            "current_streak se limita a missions_completed reescalado.",
            "Sin historial no se llama al modelo: se usa un previo del catálogo según la dificultad.",
        ],
    }


def adaptive_insights(db: Session, reports_dir: Path) -> dict[str, Any]:
    distribution = compatibility.training_distribution()
    return {
        "feature_importance": _importance(reports_dir),
        "importance_method": "Aumento del RMSE al permutar cada feature (validación cruzada por estudiante).",
        "training_distribution": (
            [
                {
                    "name": dist.name,
                    "minimum": dist.minimum,
                    "p01": dist.p01,
                    "p25": dist.p25,
                    "median": dist.median,
                    "p75": dist.p75,
                    "p99": dist.p99,
                    "maximum": dist.maximum,
                    "mean": dist.mean,
                }
                for dist in distribution.values()
            ]
            if distribution
            else []
        ),
        "compatibility": real_data_compatibility(db),
    }
