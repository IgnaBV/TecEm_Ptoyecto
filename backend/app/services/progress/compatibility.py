"""Compatibilidad entre los datos reales y los sinteticos del modelo adaptativo.

Paso previo de la Fase 7 (docs/CONTRACT_PHASE7.md §4). Dos piezas:

1. ``harmonize``: lleva las caracteristicas reales (``adaptive_features``) a la escala
   con la que se entreno el modelo. El generador sintetico simula un temario de 40
   misiones (``progress_rate = missions_completed / 40``) y RootQuest tiene 12, asi que
   se conserva la fraccion del temario completada y se reescala ``missions_completed``
   a 40. El resto se recorta a los rangos del generador.
2. ``check_against_training``: compara cada valor armonizado con la distribucion de
   ``train.csv`` (percentiles 1 y 99) y marca lo que cae fuera.

Nada de esto llama al modelo: solo prepara y audita sus entradas.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import get_settings

SYNTHETIC_TOTAL_MISSIONS = 40
TRAIN_CSV = Path("machine_learning") / "adaptive_model" / "data" / "processed" / "train.csv"

# Rangos del generador (machine_learning/adaptive_model/generate_dataset.py).
RANGES: dict[str, tuple[float, float]] = {
    "missions_completed": (0, SYNTHETIC_TOTAL_MISSIONS),
    "accuracy": (0.0, 1.0),
    "average_attempts": (1.0, 10.0),
    "average_time_seconds": (30.0, 1800.0),
    "current_streak": (0, SYNTHETIC_TOTAL_MISSIONS),
    "difficulty": (1, 5),
    "progress_rate": (0.0, 1.0),
}
FEATURES: tuple[str, ...] = tuple(RANGES)


def _clip(value: float, bounds: tuple[float, float]) -> float:
    return min(max(value, bounds[0]), bounds[1])


@dataclass(frozen=True)
class Harmonized:
    """Caracteristicas listas para el modelo y las transformaciones aplicadas."""

    features: dict[str, float]
    transformations: dict[str, str]


def harmonize(raw: dict[str, Any]) -> Harmonized | None:
    """Devuelve las features en la escala del modelo, o None si falta alguna."""
    if any(raw.get(name) is None for name in FEATURES):
        return None
    values = {name: float(raw[name]) for name in FEATURES}
    if not all(math.isfinite(value) for value in values.values()):
        return None
    notes: dict[str, str] = {}

    progress = _clip(values["progress_rate"], RANGES["progress_rate"])
    missions = round(progress * SYNTHETIC_TOTAL_MISSIONS)
    notes["missions_completed"] = (
        f"reescalado al temario sintetico: {int(values['missions_completed'])} reales -> {missions} de 40"
    )
    notes["progress_rate"] = "fraccion del temario completada (misma escala 0-1)"

    streak = min(int(values["current_streak"]), missions)
    if streak != int(values["current_streak"]):
        notes["current_streak"] = "limitada a missions_completed reescalado"

    harmonized: dict[str, float] = {
        "missions_completed": float(missions),
        "accuracy": _clip(values["accuracy"], RANGES["accuracy"]),
        "average_attempts": _clip(values["average_attempts"], RANGES["average_attempts"]),
        "average_time_seconds": _clip(values["average_time_seconds"], RANGES["average_time_seconds"]),
        "current_streak": float(streak),
        "difficulty": _clip(values["difficulty"], RANGES["difficulty"]),
        "progress_rate": progress,
    }
    for name in ("accuracy", "average_attempts", "average_time_seconds", "difficulty"):
        if harmonized[name] != values[name]:
            low, high = RANGES[name]
            notes[name] = f"recortado al rango del generador [{low:g}, {high:g}]"
    # Las variables enteras del generador se envian como int.
    for name in ("missions_completed", "current_streak", "difficulty"):
        harmonized[name] = int(round(harmonized[name]))  # type: ignore[assignment]
    return Harmonized(features=harmonized, transformations=notes)


# ---------------------------------------------------------------------------
# Distribucion de entrenamiento
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FeatureDistribution:
    name: str
    count: int
    minimum: float
    p01: float
    p25: float
    median: float
    p75: float
    p99: float
    maximum: float
    mean: float


def _quantile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return math.nan
    position = (len(sorted_values) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * fraction


@lru_cache(maxsize=4)
def _load_distribution(path_str: str) -> dict[str, FeatureDistribution] | None:
    path = Path(path_str)
    if not path.is_file():
        return None
    columns: dict[str, list[float]] = {name: [] for name in FEATURES}
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                for name in FEATURES:
                    value = row.get(name)
                    if value not in (None, ""):
                        columns[name].append(float(value))
    except (OSError, ValueError, csv.Error):
        return None
    result: dict[str, FeatureDistribution] = {}
    for name, values in columns.items():
        if not values:
            return None
        ordered = sorted(values)
        result[name] = FeatureDistribution(
            name=name,
            count=len(ordered),
            minimum=round(ordered[0], 4),
            p01=round(_quantile(ordered, 0.01), 4),
            p25=round(_quantile(ordered, 0.25), 4),
            median=round(_quantile(ordered, 0.5), 4),
            p75=round(_quantile(ordered, 0.75), 4),
            p99=round(_quantile(ordered, 0.99), 4),
            maximum=round(ordered[-1], 4),
            mean=round(sum(ordered) / len(ordered), 4),
        )
    return result


def training_distribution(root: Path | None = None) -> dict[str, FeatureDistribution] | None:
    """Percentiles de cada feature en ``train.csv`` (None si no esta disponible)."""
    base = root if root is not None else get_settings().ml_package_root_path
    return _load_distribution(str((base / TRAIN_CSV).resolve()))


@dataclass(frozen=True)
class FeatureCheck:
    name: str
    value: float
    status: str  # "in_distribution" | "out_of_distribution" | "unknown"


def check_against_training(
    features: dict[str, float], distribution: dict[str, FeatureDistribution] | None
) -> list[FeatureCheck]:
    checks: list[FeatureCheck] = []
    for name in FEATURES:
        value = float(features[name])
        if distribution is None or name not in distribution:
            status = "unknown"
        else:
            dist = distribution[name]
            status = "in_distribution" if dist.p01 <= value <= dist.p99 else "out_of_distribution"
        checks.append(FeatureCheck(name=name, value=value, status=status))
    return checks
