"""Caracteristicas del modelo adaptativo para la Fase 7 (docs/CONTRACT_PHASE6.md §8.2).

Solo calcula y expone; no llama a ``AdaptivePredictor`` ni al registro adaptativo.
Usa unicamente intentos con ``ended_at < before``: nada futuro entra en el calculo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.mission import Mission, MissionAttempt
from app.services.lab.limits import as_utc, utc_now
from app.services.progress.performance import elapsed_seconds

ADAPTIVE_METADATA_FILENAME = "adaptive_metadata.json"
HISTORY_STATUSES = ("completed", "abandoned", "expired")

# Mismo orden y nombres que "features" de adaptive_metadata.json (sin ranking_percentile).
FEATURE_NAMES: tuple[str, ...] = (
    "missions_completed",
    "accuracy",
    "average_attempts",
    "average_time_seconds",
    "current_streak",
    "difficulty",
    "progress_rate",
)

COMPATIBILITY: dict[str, str] = {
    "missions_completed": "compatible",
    "accuracy": "approximation",
    "average_attempts": "compatible",
    "average_time_seconds": "approximation",
    "current_streak": "compatible",
    "difficulty": "compatible",
    "progress_rate": "scale_mismatch",
}

INSUFFICIENT_HISTORY = "insufficient_history"


@dataclass(frozen=True)
class FeatureReport:
    """Caracteristicas calculadas hasta ``history_window_end``."""

    ready: bool
    reason: str | None
    model_version: str | None
    features: dict[str, float | int | None]
    compatibility: dict[str, str]
    computed_at: datetime
    history_window_end: datetime

    def to_dict(self) -> dict[str, Any]:
        """Version serializable a JSON (para ``features_snapshot``)."""
        return {
            "ready": self.ready,
            "reason": self.reason,
            "model_version": self.model_version,
            "features": dict(self.features),
            "compatibility": dict(self.compatibility),
            "computed_at": self.computed_at.isoformat(),
            "history_window_end": self.history_window_end.isoformat(),
        }


def read_model_version(models_dir: Path | None = None) -> str | None:
    """Version del modelo adaptativo desde su metadata; None si no esta disponible."""
    folder = models_dir if models_dir is not None else get_settings().ml_models_path
    try:
        data = json.loads((folder / ADAPTIVE_METADATA_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    version = data.get("version") if isinstance(data, dict) else None
    return version if isinstance(version, str) else None


def _rate(numerator: float, denominator: float, digits: int = 4) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, digits)


def compute_features(
    db: Session,
    user_id: int,
    *,
    before: datetime,
    next_mission_id: str | None,
) -> FeatureReport:
    """Caracteristicas del estudiante antes de ``before`` para la mision ``next_mission_id``.

    Si la mision no existe, ``difficulty`` vale None y el informe no esta listo.
    """
    before_utc = as_utc(before)
    candidates = db.scalars(
        select(MissionAttempt).where(
            MissionAttempt.user_id == user_id,
            MissionAttempt.status.in_(HISTORY_STATUSES),
            MissionAttempt.ended_at.is_not(None),
        )
    ).all()
    history = [a for a in candidates if as_utc(a.ended_at) < before_utc]  # type: ignore[arg-type]

    # Primera compleccion de cada mision: el intento completed con menor ended_at.
    first: dict[str, MissionAttempt] = {}
    for attempt in history:
        if attempt.status != "completed":
            continue
        current = first.get(attempt.mission_id)
        if current is None or as_utc(attempt.ended_at) < as_utc(current.ended_at):  # type: ignore[arg-type]
            first[attempt.mission_id] = attempt
    firsts = sorted(first.values(), key=lambda a: as_utc(a.ended_at))  # type: ignore[arg-type]

    missions_completed = len(firsts)
    total_commands = sum(a.commands_total for a in firsts)
    successful_commands = sum(a.commands_success for a in firsts)
    accuracy = _rate(successful_commands, total_commands)
    average_attempts = (
        round(sum(a.attempt_number for a in firsts) / missions_completed, 4)
        if missions_completed
        else None
    )
    average_time = (
        round(sum(elapsed_seconds(a) for a in firsts) / missions_completed, 2)
        if missions_completed
        else None
    )
    streak = 0
    for attempt in firsts:
        streak = streak + 1 if attempt.attempt_number == 1 else 0

    difficulty: int | None = None
    if next_mission_id is not None:
        mission = db.get(Mission, next_mission_id)
        difficulty = mission.difficulty if mission is not None else None
    available = db.scalars(select(Mission.id).where(Mission.available.is_(True))).all()
    progress_rate = _rate(missions_completed, len(available))

    features: dict[str, float | int | None] = {
        "missions_completed": missions_completed,
        "accuracy": accuracy,
        "average_attempts": average_attempts,
        "average_time_seconds": average_time,
        "current_streak": streak,
        "difficulty": difficulty,
        "progress_rate": progress_rate,
    }
    ordered = {name: features[name] for name in FEATURE_NAMES}
    ready = missions_completed >= 1 and all(value is not None for value in ordered.values())
    return FeatureReport(
        ready=ready,
        reason=None if ready else INSUFFICIENT_HISTORY,
        model_version=read_model_version(),
        features=ordered,
        compatibility=dict(COMPATIBILITY),
        computed_at=utc_now(),
        history_window_end=before_utc,
    )
