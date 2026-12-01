"""Generador de DATOS SINTÉTICOS de desempeño para el motor adaptativo de RootQuest.

AVISO: todo lo que produce este módulo son DATOS SINTÉTICOS simulados. No proceden
de estudiantes reales. Cada fila lleva ``is_synthetic = True`` para que nunca se
confundan con datos de uso de la plataforma.

Qué se simula
-------------
Cada estudiante virtual tiene un perfil latente (principiante, intermedio o
avanzado) y una habilidad latente continua. Ni la habilidad ni ningún otro
parámetro interno se exportan. El perfil se exporta solo en la columna ``profile``
para los reportes, y el preprocesamiento la excluye de las features.

Cada fila es una sesión: el estudiante está a punto de empezar su SIGUIENTE
misión. Las columnas predictoras describen su estado ANTES de la misión, igual que
lo vería la plataforma real. El objetivo ``next_mission_attempts`` es el número de
intentos que necesita para completar esa misión. Tras la sesión, el historial se
actualiza con el resultado: intentos reales, ejercicios acertados, tiempo y racha.
Así la sesión t+1 incorpora lo ocurrido en la sesión t y ninguna predictora de una
fila se calcula con el objetivo de esa misma fila.

Modelo del objetivo
-------------------
Probabilidad de completar la misión en cada intento (función logística)::

    p = sigmoid(B0 + B_SKILL * habilidad_t - B_DIFF * (difficulty - 3))
    habilidad_t = habilidad_0 + lr_estudiante * log1p(missions_completed)

``lr_estudiante`` depende del perfil (los principiantes aprenden más rápido) y lleva
ruido por estudiante. Así la accuracy sube con el tiempo y, a igual dificultad, los
intentos bajan con la experiencia.

Los intentos siguen una distribución geométrica (intentos hasta el primer éxito)
recortada a [1, 10]. Es ruido controlado y no determinista. Los intentos crecen con
la dificultad y bajan con la habilidad y la experiencia.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.generate_dataset
    ... --seed 42 --students 80 --output ruta.csv
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from machine_learning.common.paths import ADAPTIVE_RAW

# ---------------------------------------------------------------------------
# Parámetros del generador (documentados en el README y en el reporte)
# ---------------------------------------------------------------------------
DEFAULT_SEED = 42
DEFAULT_STUDENTS = 80
MIN_SESSIONS, MAX_SESSIONS = 6, 14  # sesiones registradas por estudiante (inclusive)
WARMUP_MIN, WARMUP_MAX = 1, 4  # misiones previas no registradas (historial inicial)
TOTAL_MISSIONS = 40  # misiones del temario: progress_rate = missions_completed / TOTAL_MISSIONS
EXERCISES_PER_MISSION = 5  # ejercicios evaluados por misión (base de accuracy)

PROFILE_PROPORTIONS: dict[str, float] = {"principiante": 0.35, "intermedio": 0.40, "avanzado": 0.25}
# Habilidad latente ~ Normal(media, SKILL_SD) según el perfil (NO se exporta).
PROFILE_SKILL_MEAN: dict[str, float] = {"principiante": -1.0, "intermedio": 0.0, "avanzado": 1.0}
SKILL_SD = 0.35

# Probabilidad de éxito por intento (logística).
B0 = -1.0
B_SKILL = 1.2
B_DIFF = 0.9

# Curva de aprendizaje: habilidad_t = habilidad_0 + lr_estudiante * log1p(missions_completed)
# lr_estudiante ~ Normal(PROFILE_LEARNING_RATE[perfil], LEARNING_RATE_SD), con mínimo LEARNING_RATE_MIN.
# Los principiantes tienen más margen de mejora y aprenden más rápido en términos absolutos.
PROFILE_LEARNING_RATE: dict[str, float] = {"principiante": 0.75, "intermedio": 0.55, "avanzado": 0.35}
LEARNING_RATE_SD = 0.12
LEARNING_RATE_MIN = 0.05

# Asignación de dificultad de la siguiente misión (la conoce la plataforma antes).
DIFF_BASE = 2.7
DIFF_SKILL = 0.45
DIFF_PROGRESS = 0.04
DIFF_NOISE_SD = 0.8

# Rangos válidos de cada columna.
RANKING_RANGE = (0.0, 1.0)
ACCURACY_RANGE = (0.0, 1.0)
PROGRESS_RANGE = (0.0, 1.0)
DIFFICULTY_RANGE = (1, 5)
ATTEMPTS_RANGE = (1, 10)
AVG_ATTEMPTS_RANGE = (1.0, 10.0)
TIME_RANGE_SECONDS = (30.0, 1800.0)
MISSIONS_RANGE = (0, TOTAL_MISSIONS)

# Tiempo por misión: log-normal centrada en TIME_BASE_SECONDS.
TIME_BASE_SECONDS = 150.0
RANKING_NOISE_SD = 0.3  # ruido (en unidades de desviación típica) del score del ranking

COLUMNS: list[str] = [
    "student_id",
    "session_id",
    "ranking_percentile",
    "missions_completed",
    "accuracy",
    "average_attempts",
    "average_time_seconds",
    "current_streak",
    "difficulty",
    "progress_rate",
    "next_mission_attempts",
]
EXTRA_COLUMNS: list[str] = ["profile", "is_synthetic"]
ALL_COLUMNS: list[str] = COLUMNS + EXTRA_COLUMNS


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


@dataclass
class _StudentState:
    """Historial acumulado de un estudiante (solo información observable)."""

    missions: int = 0
    total_attempts: int = 0
    correct: int = 0
    exercises: int = 0
    total_time: float = 0.0
    streak: int = 0  # misiones consecutivas completadas al PRIMER intento

    def snapshot(self) -> dict[str, Any]:
        return {
            "missions_completed": self.missions,
            "accuracy": round(self.correct / self.exercises, 4),
            "average_attempts": round(self.total_attempts / self.missions, 4),
            "average_time_seconds": round(self.total_time / self.missions, 2),
            "current_streak": self.streak,
            "progress_rate": round(self.missions / TOTAL_MISSIONS, 4),
        }


@dataclass
class _Simulator:
    rng: np.random.Generator
    rows: list[dict[str, Any]] = field(default_factory=list)

    @staticmethod
    def effective_skill(skill0: float, learning_rate: float, missions: int) -> float:
        """Curva de aprendizaje: la habilidad crece con la práctica (rendimientos decrecientes)."""
        return skill0 + learning_rate * float(np.log1p(missions))

    def draw_difficulty(self, skill0: float, missions: int) -> int:
        # La plataforma asigna según el nivel inicial del estudiante y su progreso en el temario.
        mean = DIFF_BASE + DIFF_SKILL * skill0 + DIFF_PROGRESS * missions
        value = int(np.rint(self.rng.normal(mean, DIFF_NOISE_SD)))
        return int(np.clip(value, *DIFFICULTY_RANGE))

    def play_mission(self, state: _StudentState, skill0: float, learning_rate: float, difficulty: int) -> int:
        """Simula la misión, actualiza el historial y devuelve los intentos reales."""
        s_eff = self.effective_skill(skill0, learning_rate, state.missions)
        p_success = _sigmoid(B0 + B_SKILL * s_eff - B_DIFF * (difficulty - 3))
        attempts = int(np.clip(self.rng.geometric(p_success), *ATTEMPTS_RANGE))

        p_correct = _sigmoid(0.6 + 1.0 * s_eff - 0.35 * (difficulty - 3))
        correct = int(self.rng.binomial(EXERCISES_PER_MISSION, p_correct))

        log_time = np.log(TIME_BASE_SECONDS) + 0.22 * (difficulty - 3) - 0.25 * s_eff + 0.12 * (attempts - 1)
        seconds = float(np.clip(np.exp(self.rng.normal(log_time, 0.3)), *TIME_RANGE_SECONDS))

        state.missions += 1
        state.total_attempts += attempts
        state.correct += correct
        state.exercises += EXERCISES_PER_MISSION
        state.total_time += seconds
        state.streak = state.streak + 1 if attempts == 1 else 0
        return attempts

    def simulate_student(self, index: int, profile: str) -> None:
        student_id = f"S{index:03d}"
        skill0 = float(self.rng.normal(PROFILE_SKILL_MEAN[profile], SKILL_SD))
        learning_rate = max(
            LEARNING_RATE_MIN, float(self.rng.normal(PROFILE_LEARNING_RATE[profile], LEARNING_RATE_SD))
        )
        state = _StudentState()
        # Misiones de calentamiento (no registradas) para tener historial inicial.
        for _ in range(int(self.rng.integers(WARMUP_MIN, WARMUP_MAX + 1))):
            self.play_mission(state, skill0, learning_rate, self.draw_difficulty(skill0, state.missions))

        n_sessions = int(self.rng.integers(MIN_SESSIONS, MAX_SESSIONS + 1))
        for session in range(1, n_sessions + 1):
            before = state.snapshot()  # estado ANTES de la sesión
            difficulty = self.draw_difficulty(skill0, state.missions)
            attempts = self.play_mission(state, skill0, learning_rate, difficulty)  # resultado = objetivo
            self.rows.append(
                {
                    "student_id": student_id,
                    "session_id": f"{student_id}-{session:02d}",
                    "session_index": session,
                    **before,
                    "difficulty": difficulty,
                    "next_mission_attempts": attempts,
                    "profile": profile,
                }
            )


def _assign_profiles(rng: np.random.Generator, n_students: int) -> list[str]:
    """Asigna perfiles con las proporciones definidas (cuotas exactas, orden aleatorio)."""
    names = list(PROFILE_PROPORTIONS)
    counts = [int(round(PROFILE_PROPORTIONS[n] * n_students)) for n in names]
    counts[-1] = n_students - sum(counts[:-1])
    profiles = [name for name, c in zip(names, counts) for _ in range(c)]
    rng.shuffle(profiles)
    return profiles


def _add_ranking(df: pd.DataFrame, rng: np.random.Generator) -> pd.Series:
    """ranking_percentile ANTES de la sesión: 0 = de los mejores, 1 = de los más rezagados.

    Para cada índice de sesión se compara a los estudiantes de la cohorte que tienen
    esa sesión con un score de rendimiento acumulado (solo historial previo)::

        score = z(accuracy) - z(average_attempts) + 0.5 * z(missions_completed) + ruido

    Luego se ordena de mejor a peor y se normaliza el puesto a [0, 1].
    """
    out = pd.Series(0.5, index=df.index, dtype=float)
    for _, group in df.groupby("session_index", sort=True):
        def z(col: str) -> pd.Series:
            std = group[col].std(ddof=0)
            return (group[col] - group[col].mean()) / std if std > 0 else group[col] * 0.0

        score = z("accuracy") - z("average_attempts") + 0.5 * z("missions_completed")
        score = score + rng.normal(0.0, RANKING_NOISE_SD, size=len(group))
        n = len(group)
        if n == 1:
            continue
        rank = score.rank(ascending=False, method="first")  # 1 = mejor
        out.loc[group.index] = ((rank - 1) / (n - 1)).round(4)
    return out


def generate(seed: int = DEFAULT_SEED, n_students: int = DEFAULT_STUDENTS) -> pd.DataFrame:
    """Genera el DataFrame SINTÉTICO completo (reproducible con ``seed``)."""
    if n_students < 2:
        raise ValueError("Se necesitan al menos 2 estudiantes")
    rng = np.random.default_rng(seed)
    sim = _Simulator(rng=rng)
    for i, profile in enumerate(_assign_profiles(rng, n_students), start=1):
        sim.simulate_student(i, profile)
    df = pd.DataFrame(sim.rows)
    df["ranking_percentile"] = _add_ranking(df, rng)
    df["is_synthetic"] = True
    return df[ALL_COLUMNS].reset_index(drop=True)


def generator_parameters(seed: int, n_students: int) -> dict[str, Any]:
    """Parámetros del generador para la procedencia del reporte."""
    return {
        "data_source": "synthetic",
        "generator": "machine_learning.adaptive_model.generate_dataset",
        "seed": seed,
        "students": n_students,
        "sessions_per_student": [MIN_SESSIONS, MAX_SESSIONS],
        "warmup_missions": [WARMUP_MIN, WARMUP_MAX],
        "total_missions": TOTAL_MISSIONS,
        "exercises_per_mission": EXERCISES_PER_MISSION,
        "profile_proportions": PROFILE_PROPORTIONS,
        "profile_skill_mean": PROFILE_SKILL_MEAN,
        "skill_sd": SKILL_SD,
        "success_logit": {"b0": B0, "b_skill": B_SKILL, "b_difficulty": B_DIFF},
        "learning_curve": {
            "formula": "skill_t = skill_0 + lr_student * log1p(missions_completed)",
            "profile_learning_rate": PROFILE_LEARNING_RATE,
            "learning_rate_sd": LEARNING_RATE_SD,
            "learning_rate_min": LEARNING_RATE_MIN,
        },
        "difficulty_assignment": {
            "base": DIFF_BASE, "skill": DIFF_SKILL, "progress": DIFF_PROGRESS, "noise_sd": DIFF_NOISE_SD,
        },
        "attempts_distribution": "geometric(p_success) clipped to [1, 10]",
        "ranking_noise_sd": RANKING_NOISE_SD,
    }


def metadata_path(csv_path: Path) -> Path:
    return csv_path.with_suffix(".meta.json")


def save(df: pd.DataFrame, output: Path, seed: int, n_students: int) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output, index=False)
    meta = generator_parameters(seed, n_students) | {"rows": len(df)}
    metadata_path(output).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Genera DATOS SINTÉTICOS para el motor adaptativo.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--students", type=int, default=DEFAULT_STUDENTS)
    parser.add_argument("--output", type=Path, default=ADAPTIVE_RAW)
    args = parser.parse_args(argv)

    df = generate(seed=args.seed, n_students=args.students)
    path = save(df, args.output, args.seed, args.students)
    print(f"[SINTÉTICO] {len(df)} registros, {df['student_id'].nunique()} estudiantes -> {path}")


if __name__ == "__main__":
    main()
