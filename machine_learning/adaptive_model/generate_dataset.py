"""Generador de DATOS SINTÉTICOS de desempeño para el motor adaptativo de RootQuest (v2).

AVISO: todo lo que produce este módulo son DATOS SINTÉTICOS simulados. No proceden
de estudiantes reales. Cada fila lleva ``is_synthetic = True`` para que nunca se
confundan con datos de uso de la plataforma.

Versión 2 (Fase 3.1)
--------------------
La v1 (congelada en ``data/v1/``) tenía 767 filas de 80 estudiantes y un objetivo
geométrico (intentos hasta el primer éxito) muy ruidoso, con pocos casos de 6–10
intentos (34 en train). La v2 mantiene el MISMO esquema de columnas y cambia el
proceso generador:

- **Tamaño**: 340 estudiantes (≥ 300) con 7–14 sesiones registradas y 2–12 misiones
  previas de calentamiento (más variedad de experiencia).
- **Efectos aleatorios por estudiante**: habilidad inicial, velocidad de aprendizaje,
  ritmo propio (tiempo, independiente de la habilidad) y dispersión propia.
- **Estudiantes que requieren más apoyo** (``needs_support``, latente): fracción por
  perfil (30 % / 10 % / 2 %) con habilidad inicial más baja y aprendizaje más lento.
  No se fuerzan intentos altos: solo se mueve el parámetro latente, y su historial
  observable (más intentos medios, menos precisión, más tiempo) lo refleja.
- **Estudiantes erráticos** (``erratic``, latente, 15 %): más dispersión en los
  intentos y una "forma" diaria más variable.
- **Rachas**: una "forma" latente AR(1) por estudiante (``form_t = ρ·form_{t-1} + ε``)
  hace que las buenas y malas sesiones vengan seguidas. ``current_streak`` la refleja
  parcialmente; la forma en sí NO se exporta.
- **Objetivo**: ``1 + NegBin(r, media = μ − 1)`` recortado a [1, 10] (10 = "10 o más"),
  con ``μ − 1 = exp(c0 + c_d·(difficulty − 3) − c_s·(habilidad_t + forma_t))``.
  La binomial negativa tiene un ruido CONTROLADO por ``r`` (la geométrica de la v1 es
  el caso extremo ``r = 1``). No hay ninguna relación determinista: con la misma
  información latente el resultado sigue siendo aleatorio.

Las columnas predictoras describen el estado ANTES de la misión; el objetivo de la
sesión t solo entra en el historial de la sesión t+1.

``generate_with_latent`` devuelve además, por fila, el estado latente y la
**esperanza exacta** ``E[y | estado latente]``. Sirve para estimar el techo de Bayes
(el error mínimo que puede lograr cualquier modelo) en el reporte del dataset. Esas
columnas latentes NUNCA se guardan en el CSV ni se usan como features.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.generate_dataset
    ... --seed 42 --students 340 --output ruta.csv
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import nbinom

from machine_learning.common.paths import ADAPTIVE_RAW

GENERATOR_VERSION = "2.0.0"

# ---------------------------------------------------------------------------
# Parámetros del generador (documentados en el README y en el reporte)
# ---------------------------------------------------------------------------
DEFAULT_SEED = 42
DEFAULT_STUDENTS = 340
MIN_SESSIONS, MAX_SESSIONS = 7, 14  # sesiones registradas por estudiante (inclusive)
WARMUP_MIN, WARMUP_MAX = 1, 8  # misiones previas no registradas (historial inicial)
TOTAL_MISSIONS = 40  # misiones del temario: progress_rate = missions_completed / TOTAL_MISSIONS
EXERCISES_PER_MISSION = 5  # ejercicios evaluados por misión (base de accuracy)

PROFILE_PROPORTIONS: dict[str, float] = {"principiante": 0.35, "intermedio": 0.40, "avanzado": 0.25}
# Habilidad latente inicial ~ Normal(media, SKILL_SD) según el perfil (NO se exporta).
PROFILE_SKILL_MEAN: dict[str, float] = {"principiante": -0.9, "intermedio": 0.0, "avanzado": 1.0}
SKILL_SD = 0.45

# Curva de aprendizaje: habilidad_t = habilidad_0 + lr_estudiante * log1p(missions_completed)
PROFILE_LEARNING_RATE: dict[str, float] = {"principiante": 0.70, "intermedio": 0.50, "avanzado": 0.30}
LEARNING_RATE_SD = 0.10
LEARNING_RATE_MIN = 0.02

# Estudiantes que requieren más apoyo (latente): probabilidad por perfil y efecto.
SUPPORT_PROBABILITY: dict[str, float] = {"principiante": 0.30, "intermedio": 0.10, "avanzado": 0.02}
SUPPORT_SKILL_SHIFT = -1.0
SUPPORT_LEARNING_FACTOR = 0.5

# Estudiantes erráticos (latente): más dispersión y forma más variable.
ERRATIC_PROBABILITY = 0.15
DISPERSION_NORMAL = (4.0, 8.0)  # r ~ Uniforme(4, 8): ruido moderado
DISPERSION_ERRATIC = (1.0, 1.8)  # r ~ Uniforme(1, 1.8): casi geométrica, muy ruidosa

# Forma diaria latente AR(1) (rachas): form_t = FORM_RHO * form_{t-1} + Normal(0, sd)
FORM_RHO = 0.6
FORM_SD_NORMAL = 0.30
FORM_SD_ERRATIC = 0.60

# Intentos esperados: mu - 1 = exp(C0 + C_DIFF * (difficulty - 3) - C_SKILL * (habilidad_t + forma_t))
C0 = 0.55
C_DIFF = 0.50
C_SKILL = 0.80

# Precisión por misión: aciertos ~ Binomial(5, sigmoid(A0 + A_SKILL*(h+forma) - A_DIFF*(d-3)))
A0, A_SKILL, A_DIFF = 0.5, 0.9, 0.35

# Tiempo por misión (log-normal): log t = log(150) + 0.2(d-3) - 0.2 h + 0.10 (intentos-1) + ritmo + ruido
TIME_BASE_SECONDS = 150.0
TIME_DIFF, TIME_SKILL, TIME_ATTEMPTS, TIME_NOISE_SD = 0.20, 0.20, 0.10, 0.30
PACE_SD = 0.25  # ritmo propio del estudiante (efecto aleatorio, independiente de la habilidad)

# Asignación de dificultad de la siguiente misión (la conoce la plataforma antes).
DIFF_BASE = 3.0
DIFF_SKILL = 0.25
DIFF_PROGRESS = 0.02  # por misión completada respecto a 10
DIFF_NOISE_SD = 1.0

# Rangos válidos de cada columna.
RANKING_RANGE = (0.0, 1.0)
ACCURACY_RANGE = (0.0, 1.0)
PROGRESS_RANGE = (0.0, 1.0)
DIFFICULTY_RANGE = (1, 5)
ATTEMPTS_RANGE = (1, 10)
AVG_ATTEMPTS_RANGE = (1.0, 10.0)
TIME_RANGE_SECONDS = (30.0, 1800.0)
MISSIONS_RANGE = (0, TOTAL_MISSIONS)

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
# Columnas latentes (solo análisis; NUNCA en el CSV ni como features).
LATENT_COLUMNS: list[str] = [
    "session_id", "expected_attempts", "conditional_variance", "skill_t", "form_t",
    "dispersion", "needs_support", "erratic",
]


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def expected_extra_attempts(skill_t: float, form_t: float, difficulty: int) -> float:
    """Media de los intentos ADICIONALES (μ − 1) dado el estado latente."""
    return float(np.exp(C0 + C_DIFF * (difficulty - 3) - C_SKILL * (skill_t + form_t)))


def clipped_moments(extra_mean: float, dispersion: float) -> tuple[float, float]:
    """E[y] y Var[y] exactos de ``y = min(1 + NegBin(r, media), 10)``."""
    p = dispersion / (dispersion + extra_mean)
    k = np.arange(0, ATTEMPTS_RANGE[1] - 1)  # 0..8 -> y = 1..9
    pmf = nbinom.pmf(k, dispersion, p)
    tail = max(0.0, 1.0 - float(pmf.sum()))  # P(y = 10, censurado)
    values = np.append(k + 1.0, float(ATTEMPTS_RANGE[1]))
    probs = np.append(pmf, tail)
    mean = float((values * probs).sum())
    var = float(((values - mean) ** 2 * probs).sum())
    return mean, var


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
class _Student:
    """Parámetros latentes del estudiante (NO se exportan)."""

    skill0: float
    learning_rate: float
    pace: float
    dispersion: float
    form_sd: float
    needs_support: bool
    erratic: bool
    form: float = 0.0


@dataclass
class _Simulator:
    rng: np.random.Generator
    rows: list[dict[str, Any]] = field(default_factory=list)
    latent: list[dict[str, Any]] = field(default_factory=list)

    @staticmethod
    def effective_skill(stu: _Student, missions: int) -> float:
        """Curva de aprendizaje: la habilidad crece con la práctica (rendimientos decrecientes)."""
        return stu.skill0 + stu.learning_rate * float(np.log1p(missions))

    def draw_student(self, profile: str) -> _Student:
        rng = self.rng
        needs_support = bool(rng.random() < SUPPORT_PROBABILITY[profile])
        erratic = bool(rng.random() < ERRATIC_PROBABILITY)
        skill0 = float(rng.normal(PROFILE_SKILL_MEAN[profile], SKILL_SD))
        lr = max(LEARNING_RATE_MIN, float(rng.normal(PROFILE_LEARNING_RATE[profile], LEARNING_RATE_SD)))
        if needs_support:
            skill0 += SUPPORT_SKILL_SHIFT
            lr *= SUPPORT_LEARNING_FACTOR
        pace = float(rng.normal(0.0, PACE_SD))
        lo, hi = DISPERSION_ERRATIC if erratic else DISPERSION_NORMAL
        dispersion = float(rng.uniform(lo, hi))
        form_sd = FORM_SD_ERRATIC if erratic else FORM_SD_NORMAL
        form = float(rng.normal(0.0, form_sd))
        return _Student(skill0, lr, pace, dispersion, form_sd, needs_support, erratic, form)

    def draw_difficulty(self, stu: _Student, missions: int) -> int:
        # La plataforma asigna según el nivel inicial del estudiante y su progreso en el temario.
        mean = DIFF_BASE + DIFF_SKILL * stu.skill0 + DIFF_PROGRESS * (missions - 10)
        value = int(np.rint(self.rng.normal(mean, DIFF_NOISE_SD)))
        return int(np.clip(value, *DIFFICULTY_RANGE))

    def play_mission(self, state: _StudentState, stu: _Student, difficulty: int) -> tuple[int, dict[str, float]]:
        """Simula la misión, actualiza el historial y devuelve (intentos reales, estado latente)."""
        rng = self.rng
        stu.form = FORM_RHO * stu.form + float(rng.normal(0.0, stu.form_sd))
        s_eff = self.effective_skill(stu, state.missions)
        extra = expected_extra_attempts(s_eff, stu.form, difficulty)
        p = stu.dispersion / (stu.dispersion + extra)
        attempts = int(np.clip(1 + rng.negative_binomial(stu.dispersion, p), *ATTEMPTS_RANGE))

        p_correct = _sigmoid(A0 + A_SKILL * (s_eff + stu.form) - A_DIFF * (difficulty - 3))
        correct = int(rng.binomial(EXERCISES_PER_MISSION, p_correct))

        log_time = (np.log(TIME_BASE_SECONDS) + TIME_DIFF * (difficulty - 3) - TIME_SKILL * s_eff
                    + TIME_ATTEMPTS * (attempts - 1) + stu.pace)
        seconds = float(np.clip(np.exp(rng.normal(log_time, TIME_NOISE_SD)), *TIME_RANGE_SECONDS))

        state.missions += 1
        state.total_attempts += attempts
        state.correct += correct
        state.exercises += EXERCISES_PER_MISSION
        state.total_time += seconds
        state.streak = state.streak + 1 if attempts == 1 else 0
        return attempts, {"skill_t": s_eff, "form_t": stu.form, "extra_mean": extra}

    def simulate_student(self, index: int, profile: str) -> None:
        student_id = f"S{index:03d}"
        stu = self.draw_student(profile)
        state = _StudentState()
        for _ in range(int(self.rng.integers(WARMUP_MIN, WARMUP_MAX + 1))):
            self.play_mission(state, stu, self.draw_difficulty(stu, state.missions))

        n_sessions = int(self.rng.integers(MIN_SESSIONS, MAX_SESSIONS + 1))
        for session in range(1, n_sessions + 1):
            before = state.snapshot()  # estado ANTES de la sesión
            difficulty = self.draw_difficulty(stu, state.missions)
            attempts, lat = self.play_mission(state, stu, difficulty)  # resultado = objetivo
            session_id = f"{student_id}-{session:02d}"
            self.rows.append({
                "student_id": student_id,
                "session_id": session_id,
                "session_index": session,
                **before,
                "difficulty": difficulty,
                "next_mission_attempts": attempts,
                "profile": profile,
            })
            mean, var = clipped_moments(lat["extra_mean"], stu.dispersion)
            self.latent.append({
                "session_id": session_id, "expected_attempts": mean, "conditional_variance": var,
                "skill_t": lat["skill_t"], "form_t": lat["form_t"], "dispersion": stu.dispersion,
                "needs_support": stu.needs_support, "erratic": stu.erratic,
            })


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


def generate_with_latent(seed: int = DEFAULT_SEED, n_students: int = DEFAULT_STUDENTS) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(datos observables, estado latente por fila). El latente es SOLO para análisis."""
    if n_students < 2:
        raise ValueError("Se necesitan al menos 2 estudiantes")
    rng = np.random.default_rng(seed)
    sim = _Simulator(rng=rng)
    for i, profile in enumerate(_assign_profiles(rng, n_students), start=1):
        sim.simulate_student(i, profile)
    df = pd.DataFrame(sim.rows)
    df["ranking_percentile"] = _add_ranking(df, rng)
    df["is_synthetic"] = True
    latent = pd.DataFrame(sim.latent, columns=LATENT_COLUMNS)
    return df[ALL_COLUMNS].reset_index(drop=True), latent.reset_index(drop=True)


def generate(seed: int = DEFAULT_SEED, n_students: int = DEFAULT_STUDENTS) -> pd.DataFrame:
    """Genera el DataFrame SINTÉTICO observable (reproducible con ``seed``)."""
    return generate_with_latent(seed, n_students)[0]


def generator_parameters(seed: int, n_students: int) -> dict[str, Any]:
    """Parámetros del generador para la procedencia del reporte."""
    return {
        "data_source": "synthetic",
        "generator": "machine_learning.adaptive_model.generate_dataset",
        "generator_version": GENERATOR_VERSION,
        "seed": seed,
        "students": n_students,
        "sessions_per_student": [MIN_SESSIONS, MAX_SESSIONS],
        "warmup_missions": [WARMUP_MIN, WARMUP_MAX],
        "total_missions": TOTAL_MISSIONS,
        "exercises_per_mission": EXERCISES_PER_MISSION,
        "profile_proportions": PROFILE_PROPORTIONS,
        "profile_skill_mean": PROFILE_SKILL_MEAN,
        "skill_sd": SKILL_SD,
        "learning_curve": {
            "formula": "skill_t = skill_0 + lr_student * log1p(missions_completed)",
            "profile_learning_rate": PROFILE_LEARNING_RATE,
            "learning_rate_sd": LEARNING_RATE_SD,
            "learning_rate_min": LEARNING_RATE_MIN,
        },
        "needs_support": {
            "probability_by_profile": SUPPORT_PROBABILITY,
            "skill_shift": SUPPORT_SKILL_SHIFT,
            "learning_rate_factor": SUPPORT_LEARNING_FACTOR,
        },
        "erratic": {
            "probability": ERRATIC_PROBABILITY,
            "dispersion_normal": DISPERSION_NORMAL,
            "dispersion_erratic": DISPERSION_ERRATIC,
            "form_sd_normal": FORM_SD_NORMAL,
            "form_sd_erratic": FORM_SD_ERRATIC,
        },
        "form_ar1": {"rho": FORM_RHO, "formula": "form_t = rho * form_{t-1} + Normal(0, form_sd)"},
        "attempts_model": {
            "formula": "y = min(1 + NegBin(r, mean = mu - 1), 10); "
                       "mu - 1 = exp(c0 + c_diff*(difficulty-3) - c_skill*(skill_t + form_t))",
            "c0": C0, "c_diff": C_DIFF, "c_skill": C_SKILL,
        },
        "accuracy_model": {"a0": A0, "a_skill": A_SKILL, "a_diff": A_DIFF},
        "time_model": {
            "base_seconds": TIME_BASE_SECONDS, "difficulty": TIME_DIFF, "skill": TIME_SKILL,
            "attempts": TIME_ATTEMPTS, "noise_sd": TIME_NOISE_SD, "pace_sd": PACE_SD,
        },
        "difficulty_assignment": {
            "base": DIFF_BASE, "skill": DIFF_SKILL, "progress": DIFF_PROGRESS, "noise_sd": DIFF_NOISE_SD,
        },
        "attempts_distribution": "1 + NegBin(r_student, mean) clipped to [1, 10] (10 = '10 o más')",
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
