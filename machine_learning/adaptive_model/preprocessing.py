"""Validación, separación X/y, división por estudiante y reportes del dataset adaptativo.

El dataset es SINTÉTICO (ver ``generate_dataset``). Este módulo no entrena modelos.

Decisión: SIN escalado ni normalización. El modelo previsto es un
``GradientBoostingRegressor`` basado en árboles; los cortes de los árboles no
dependen de la escala de las variables, así que escalar no aporta nada y solo
añadiría un paso que habría que replicar en el backend.

Uso (desde la raíz del repo)::

    backend\\.venv\\Scripts\\python.exe -m machine_learning.adaptive_model.preprocessing
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from machine_learning.adaptive_model import generate_dataset as gen
from machine_learning.adaptive_model import separability as sep
from machine_learning.common.model_versions import report_dir
from machine_learning.common.paths import ADAPTIVE_PROCESSED_DIR, ADAPTIVE_RAW
from machine_learning.common.reporting import (
    describe_numeric,
    markdown_table,
    missing_values,
    value_counts,
    write_json,
    write_markdown,
)
from machine_learning.common.splitting import (
    DEFAULT_SEED,
    DEFAULT_TEST_SIZE,
    assert_no_group_leakage,
    group_split,
    shared_groups,
)

DType = Literal["str", "int", "float", "bool"]

DATASET_VERSION = "2.0.0"
# Fase 3.1: el reporte del dataset va a la carpeta de su versión, nunca a la raíz de reports/.
DEFAULT_REPORTS_DIR = report_dir("adaptive", DATASET_VERSION)

GENERATOR_CHANGES_V2: list[str] = [
    "Tamaño: 340 estudiantes (v1: 80) con 7-14 sesiones registradas (v1: 6-14) y 1-8 misiones de calentamiento "
    "(v1: 1-4).",
    "Objetivo: 1 + NegBin(r, media = mu - 1) recortado a [1, 10] (v1: geométrica, que es el caso r = 1, el más "
    "ruidoso). mu - 1 = exp(0.55 + 0.50*(difficulty-3) - 0.80*(habilidad_t + forma_t)).",
    "Efectos aleatorios por estudiante: habilidad inicial (sd 0.45), velocidad de aprendizaje, ritmo propio en el "
    "tiempo (sd 0.25 en log, independiente de la habilidad) y dispersión propia r.",
    "Estudiantes que requieren más apoyo (latente, 30 % / 10 % / 2 % por perfil): habilidad inicial -1.0 y "
    "aprendizaje x0.5. No se fuerzan intentos: solo cambia el parámetro latente y su historial lo refleja.",
    "Estudiantes erráticos (latente, 15 %): r ~ U(1, 1.8) (frente a U(4, 8)) y forma diaria más variable.",
    "Rachas: forma latente AR(1) por estudiante (rho 0.6), no observable; current_streak la refleja en parte.",
    "Dificultad: round(N(3.0 + 0.25*habilidad_0 + 0.02*(misiones - 10), 1.0)) en [1, 5]: distribución más ancha "
    "y menos adaptada a la habilidad que en la v1.",
    "Mismo esquema de columnas, is_synthetic = True y semilla fija (42).",
]


@dataclass(frozen=True)
class ColumnSpec:
    """Especificación declarativa de una columna."""

    dtype: DType
    description: str
    min: float | None = None
    max: float | None = None
    allowed: tuple[Any, ...] | None = None


SCHEMA: dict[str, ColumnSpec] = {
    "student_id": ColumnSpec("str", "Identificador del estudiante virtual (p. ej. S001)."),
    "session_id": ColumnSpec("str", "Identificador global de la sesión (S001-05), ordenado en el tiempo."),
    "ranking_percentile": ColumnSpec(
        "float", "Posición relativa en el ranking ANTES de la sesión (0 = de los mejores, 1 = de los más rezagados).",
        *gen.RANKING_RANGE,
    ),
    "missions_completed": ColumnSpec("int", "Misiones completadas antes de la sesión (acumulado).", *gen.MISSIONS_RANGE),
    "accuracy": ColumnSpec("float", "Precisión histórica en ejercicios hasta la sesión.", *gen.ACCURACY_RANGE),
    "average_attempts": ColumnSpec("float", "Media histórica de intentos por misión.", *gen.AVG_ATTEMPTS_RANGE),
    "average_time_seconds": ColumnSpec("float", "Tiempo medio histórico por misión (s).", *gen.TIME_RANGE_SECONDS),
    "current_streak": ColumnSpec(
        "int", "Misiones consecutivas completadas al primer intento (≤ missions_completed).", 0, gen.TOTAL_MISSIONS,
    ),
    "difficulty": ColumnSpec("int", "Dificultad (1–5) de la SIGUIENTE misión, conocida antes de empezarla.",
                             *gen.DIFFICULTY_RANGE),
    "progress_rate": ColumnSpec("float", "Fracción del temario completada antes de la sesión.", *gen.PROGRESS_RANGE),
    "next_mission_attempts": ColumnSpec("int", "OBJETIVO: intentos para completar la siguiente misión.",
                                        *gen.ATTEMPTS_RANGE),
    "profile": ColumnSpec("str", "Perfil latente simulado (solo para reportes).",
                          allowed=tuple(gen.PROFILE_PROPORTIONS)),
    "is_synthetic": ColumnSpec("bool", "Siempre True: marca de DATOS SINTÉTICOS.", allowed=(True,)),
}

ID_COLUMNS: list[str] = ["student_id", "session_id"]
FEATURE_COLUMNS: list[str] = [
    "ranking_percentile",
    "missions_completed",
    "accuracy",
    "average_attempts",
    "average_time_seconds",
    "current_streak",
    "difficulty",
    "progress_rate",
]
TARGET_COLUMN = "next_mission_attempts"
EXCLUDED_COLUMNS: dict[str, str] = {
    "student_id": "Identificador: no generaliza a estudiantes nuevos y se usa como grupo del split.",
    "session_id": "Identificador único por fila: no aporta información predictiva y provocaría memorización.",
    "profile": "Perfil latente de la simulación: en producción no existe, y usarlo filtraría la habilidad oculta.",
    "is_synthetic": "Constante (siempre True): marca de procedencia, sin varianza ni valor predictivo.",
}
NUMERIC_COLUMNS: list[str] = FEATURE_COLUMNS + [TARGET_COLUMN]


# ---------------------------------------------------------------------------
# Validaciones
# ---------------------------------------------------------------------------
def _dtype_ok(series: pd.Series, dtype: DType) -> bool:
    if dtype == "str":
        return pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series)
    if dtype == "int":
        return pd.api.types.is_integer_dtype(series)
    if dtype == "float":
        return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    return pd.api.types.is_bool_dtype(series)


def validate_types(df: pd.DataFrame, schema: dict[str, ColumnSpec] = SCHEMA) -> dict[str, str]:
    """Columnas ausentes o con tipo incorrecto → mensaje. Vacío si todo es correcto."""
    problems: dict[str, str] = {}
    for col, spec in schema.items():
        if col not in df.columns:
            problems[col] = "columna ausente"
        elif not _dtype_ok(df[col], spec.dtype):
            problems[col] = f"tipo {df[col].dtype}, se esperaba {spec.dtype}"
    return problems


def detect_missing(df: pd.DataFrame) -> dict[str, int]:
    """Columnas con valores ausentes (NaN/None) → número de ausentes."""
    return {col: n for col, n in missing_values(df).items() if n > 0}


def validate_ranges(df: pd.DataFrame, schema: dict[str, ColumnSpec] = SCHEMA) -> dict[str, dict[str, Any]]:
    """Violaciones de rango/valores permitidos por columna, más reglas de coherencia.

    Devuelve ``{columna_o_regla: {"count": n, "examples": [session_id, ...]}}``.
    """
    violations: dict[str, dict[str, Any]] = {}
    ids = df["session_id"] if "session_id" in df.columns else pd.Series(df.index, index=df.index)

    def record(name: str, mask: pd.Series) -> None:
        mask = mask.fillna(False).astype(bool)
        if mask.any():
            violations[name] = {"count": int(mask.sum()), "examples": [str(v) for v in ids[mask].head(5)]}

    for col, spec in schema.items():
        if col not in df.columns:
            continue
        s = df[col]
        if spec.min is not None or spec.max is not None:
            num = pd.to_numeric(s, errors="coerce")
            bad = num.isna() & s.notna()
            if spec.min is not None:
                bad |= num < spec.min
            if spec.max is not None:
                bad |= num > spec.max
            if spec.dtype == "int":
                bad |= num.notna() & (num != num.round())
            record(col, bad)
        if spec.allowed is not None:
            record(col, s.notna() & ~s.isin(spec.allowed))

    cols = set(df.columns)
    if {"current_streak", "missions_completed"} <= cols:
        record("rule:current_streak<=missions_completed", df["current_streak"] > df["missions_completed"])
    if {"progress_rate", "missions_completed"} <= cols:
        expected = df["missions_completed"] / gen.TOTAL_MISSIONS
        record("rule:progress_rate==missions_completed/total", (df["progress_rate"] - expected).abs() > 1e-3)
    if {"student_id", "session_id", "missions_completed"} <= cols:
        ordered = df.sort_values(["student_id", "session_id"])
        diffs = ordered.groupby("student_id")["missions_completed"].diff()
        record("rule:missions_completed_non_decreasing", (diffs < 0).reindex(df.index))
    return violations


def detect_duplicates(df: pd.DataFrame) -> dict[str, int]:
    """Filas idénticas y ``session_id`` repetidos."""
    return {
        "duplicate_rows": int(df.duplicated().sum()),
        "duplicate_session_ids": int(df["session_id"].duplicated().sum()) if "session_id" in df.columns else 0,
    }


def run_validations(df: pd.DataFrame) -> dict[str, Any]:
    types = validate_types(df)
    missing = detect_missing(df)
    ranges = validate_ranges(df)
    dups = detect_duplicates(df)
    return {
        "types": types,
        "missing": missing,
        "ranges": ranges,
        "duplicates": dups,
        "column_order_ok": list(df.columns[: len(gen.COLUMNS)]) == gen.COLUMNS,
        "passed": not types and not missing and not ranges and not any(dups.values())
        and list(df.columns[: len(gen.COLUMNS)]) == gen.COLUMNS,
    }


# ---------------------------------------------------------------------------
# Separación y división
# ---------------------------------------------------------------------------
def split_features_target(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """(X, y): X solo con FEATURE_COLUMNS (sin ids, perfil ni objetivo)."""
    X = df[FEATURE_COLUMNS].copy()
    y = df[TARGET_COLUMN].copy()
    forbidden = (set(EXCLUDED_COLUMNS) | {TARGET_COLUMN}) & set(X.columns)
    if forbidden:
        raise ValueError(f"Columnas prohibidas en X: {sorted(forbidden)}")
    return X, y


def split_dataset(
    df: pd.DataFrame, test_size: float = DEFAULT_TEST_SIZE, seed: int = DEFAULT_SEED
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Divide por ``student_id`` (≈ 80/20 de estudiantes) y verifica que no hay contaminación."""
    train, test = group_split(df, group_col="student_id", test_size=test_size, seed=seed)
    assert_no_group_leakage(train, test, "student_id")
    return train, test


# ---------------------------------------------------------------------------
# Descripción
# ---------------------------------------------------------------------------
def _correlations(df: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Pearson y Spearman (Pearson sobre rangos) de cada feature con el objetivo."""
    target = df[TARGET_COLUMN].astype(float)
    target_rank = target.rank()
    out: dict[str, dict[str, float]] = {}
    for col in FEATURE_COLUMNS:
        x = df[col].astype(float)
        out[col] = {"pearson": float(x.corr(target)), "spearman": float(x.rank().corr(target_rank))}
    return out


def partial_spearman(df: pd.DataFrame, x: str, y: str, control: str) -> float:
    """Correlación parcial de Spearman entre ``x`` e ``y`` controlando ``control``.

    Se calcula con rangos: residuos de la regresión lineal de rank(x) y rank(y) sobre
    rank(control), y después Pearson entre ambos residuos.
    """
    r = df[[x, y, control]].astype(float).rank()

    def resid(col: str) -> np.ndarray:
        slope, intercept = np.polyfit(r[control], r[col], 1)
        return (r[col] - (slope * r[control] + intercept)).to_numpy()

    return float(np.corrcoef(resid(x), resid(y))[0, 1])


def session_position(df: pd.DataFrame, parts: int) -> pd.Series:
    """Parte (0..parts-1) de la trayectoria de cada estudiante a la que pertenece la fila."""
    order = df.sort_values(["student_id", "session_id"])
    pos = order.groupby("student_id").cumcount()
    size = order.groupby("student_id")["session_id"].transform("size")
    return (pos * parts // size).astype(int).reindex(df.index)


def experience_analysis(df: pd.DataFrame) -> dict[str, Any]:
    """Coherencia del aprendizaje: evolución por tercios y efecto de la experiencia a igual difficulty."""
    tmp = df.assign(_tercile=session_position(df, 3), _half=session_position(df, 2))
    out: dict[str, Any] = {
        "partial_spearman_missions_completed_vs_target_given_difficulty": partial_spearman(
            df, "missions_completed", TARGET_COLUMN, "difficulty"
        ),
        "target_by_difficulty_and_half": {
            str(d): {
                "first_half_mean": float(g.loc[g["_half"] == 0, TARGET_COLUMN].mean()),
                "second_half_mean": float(g.loc[g["_half"] == 1, TARGET_COLUMN].mean()),
                "first_half_n": int((g["_half"] == 0).sum()),
                "second_half_n": int((g["_half"] == 1).sum()),
            }
            for d, g in tmp.groupby("difficulty")
        },
    }
    if "profile" in df.columns:
        for key, col in (("accuracy_by_profile_tercile", "accuracy"), ("target_by_profile_tercile", TARGET_COLUMN)):
            table = tmp.pivot_table(index="profile", columns="_tercile", values=col, aggfunc="mean")
            out[key] = {str(p): {f"T{int(t) + 1}": float(v) for t, v in row.items()} for p, row in table.iterrows()}
    return out


def describe(df: pd.DataFrame) -> dict[str, Any]:
    """Resumen del dataset: tamaños, distribuciones, estadísticas y correlaciones."""
    sessions = df.groupby("student_id").size()
    info: dict[str, Any] = {
        "records": len(df),
        "students": int(df["student_id"].nunique()),
        "sessions_per_student": {
            "min": int(sessions.min()), "mean": float(sessions.mean()), "max": int(sessions.max()),
        },
        "difficulty_distribution": value_counts(df["difficulty"]),
        "target_distribution": value_counts(df[TARGET_COLUMN]),
        "numeric_stats": describe_numeric(df, NUMERIC_COLUMNS),
        "correlations_with_target": _correlations(df),
        "experience": experience_analysis(df),
        "target_mean_by_difficulty": {str(k): float(v) for k, v in df.groupby("difficulty")[TARGET_COLUMN].mean().items()},
    }
    if "profile" in df.columns:
        info["profile_distribution_records"] = value_counts(df["profile"])
        info["profile_distribution_students"] = value_counts(df.drop_duplicates("student_id")["profile"])
        info["target_mean_by_profile"] = {str(k): float(v) for k, v in df.groupby("profile")[TARGET_COLUMN].mean().items()}
    return info


# ---------------------------------------------------------------------------
# Reportes
# ---------------------------------------------------------------------------
def _load_provenance(input_path: Path) -> dict[str, Any]:
    meta_path = gen.metadata_path(input_path)
    if meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))
    return {"data_source": "synthetic", "note": f"No se encontró {meta_path.name}; parámetros desconocidos."}


SEGMENT_BINS: list[tuple[str, int, int]] = [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10)]


def target_segments(df: pd.DataFrame, train: pd.DataFrame, test: pd.DataFrame) -> dict[str, Any]:
    """Filas por segmento del objetivo (1-2, 3-5, 6-10) en total, train y test, y estudiantes con 6-10."""
    out: dict[str, Any] = {}
    for name, part in (("all", df), ("train", train), ("test", test)):
        y = part[TARGET_COLUMN]
        out[name] = {
            seg: {"n": int(((y >= lo) & (y <= hi)).sum()), "share": float(((y >= lo) & (y <= hi)).mean())}
            for seg, lo, hi in SEGMENT_BINS
        }
    hard_students = df.loc[df[TARGET_COLUMN] >= 6, "student_id"]
    out["students_with_any_6_10"] = int(hard_students.nunique())
    out["students_with_ge2_6_10"] = int((hard_students.value_counts() >= 2).sum())
    out["skewness"] = float(df[TARGET_COLUMN].skew())
    out["mean"] = float(df[TARGET_COLUMN].mean())
    out["median"] = float(df[TARGET_COLUMN].median())
    return out


def separability_from_generator(
    df: pd.DataFrame, train: pd.DataFrame, test: pd.DataFrame, provenance: dict[str, Any]
) -> dict[str, Any]:
    """Regenera el estado latente con la semilla de la procedencia y analiza la separabilidad.

    Solo se hace si el CSV coincide (tras el redondeo del CSV) con lo que produce el
    generador con esa semilla; si no, el análisis no está disponible.
    """
    if provenance.get("generator_version") != gen.GENERATOR_VERSION or "seed" not in provenance:
        return {"available": False, "reason": "procedencia sin generator_version 2.0.0 o sin semilla"}
    regen, latent = gen.generate_with_latent(int(provenance["seed"]), int(provenance["students"]))
    same = (
        len(regen) == len(df)
        and (regen["session_id"].to_numpy() == df["session_id"].to_numpy()).all()
        and np.allclose(regen[FEATURE_COLUMNS].to_numpy(float), df[FEATURE_COLUMNS].to_numpy(float), atol=1e-6)
        and (regen[TARGET_COLUMN].to_numpy() == df[TARGET_COLUMN].to_numpy()).all()
    )
    if not same:
        return {"available": False, "reason": "el CSV no coincide con el generador para esa semilla"}
    return {"available": True, **sep.analyze(df, latent, set(train["student_id"]), set(test["student_id"]))}


def build_report(
    df: pd.DataFrame, train: pd.DataFrame, test: pd.DataFrame, input_path: Path, with_separability: bool = True
) -> dict[str, Any]:
    validations = run_validations(df)
    provenance = _load_provenance(input_path)
    return {
        "dataset": "adaptive_model / student_performance",
        "dataset_version": provenance.get("generator_version", "1.0.0"),
        "data_source": "SYNTHETIC",
        "warning": "DATOS SINTÉTICOS generados por simulación; no proceden de estudiantes reales.",
        "provenance": provenance,
        "generator_changes_v2": GENERATOR_CHANGES_V2,
        "summary": describe(df),
        "target_segments": target_segments(df, train, test),
        "split": {
            "method": "GroupShuffleSplit por student_id (machine_learning.common.splitting.group_split)",
            "seed": DEFAULT_SEED,
            "test_size_students": DEFAULT_TEST_SIZE,
            "train": {"records": len(train), "students": int(train["student_id"].nunique())},
            "test": {"records": len(test), "students": int(test["student_id"].nunique())},
            "test_fraction_records": len(test) / len(df),
            "test_fraction_students": test["student_id"].nunique() / df["student_id"].nunique(),
            "shared_students": sorted(map(str, shared_groups(train, test, "student_id"))),
            "target_distribution_train": value_counts(train[TARGET_COLUMN]),
            "target_distribution_test": value_counts(test[TARGET_COLUMN]),
        },
        "features": FEATURE_COLUMNS,
        "target": TARGET_COLUMN,
        "excluded_columns": EXCLUDED_COLUMNS,
        "scaling": "Ninguno: Gradient Boosting (árboles) es invariante a la escala de las features.",
        "missing_values": missing_values(df),
        "duplicates": validations["duplicates"],
        "validations": validations,
        "separability": separability_from_generator(df, train, test, provenance) if with_separability
        else {"available": False, "reason": "desactivado"},
    }


def _fmt(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, float) else str(v)


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    sp = report["split"]
    v = report["validations"]
    prov = report["provenance"]
    lines = [
        "# Reporte del dataset adaptativo (student_performance)",
        "",
        "> **DATOS SINTÉTICOS.** Generados por simulación; no proceden de estudiantes reales. "
        "Este reporte describe el dataset: no contiene métricas de ningún modelo entrenado.",
        "",
        "## Procedencia",
        "",
        f"- Versión del dataset: `{report.get('dataset_version', '?')}`",
        f"- Origen: `{prov.get('data_source')}` · generador `{prov.get('generator', '?')}`",
        f"- Semilla: `{prov.get('seed', '?')}` · estudiantes: `{prov.get('students', '?')}` · "
        f"sesiones por estudiante: `{prov.get('sessions_per_student', '?')}` · misiones del temario: "
        f"`{prov.get('total_missions', '?')}`",
        f"- Proporciones de perfil: `{prov.get('profile_proportions', '?')}`",
        f"- Objetivo simulado: `{prov.get('attempts_distribution', '?')}`",
        f"- Modelo de intentos: `{prov.get('attempts_model', prov.get('success_logit', '?'))}`",
        "",
        "## Cambios del generador v2 (frente a la v1 congelada en `data/v1/`)",
        "",
        *[f"- {c}" for c in report.get("generator_changes_v2", [])],
        "",
        "## Tamaño",
        "",
        markdown_table(
            ["Conjunto", "Registros", "Estudiantes"],
            [
                ["Total", s["records"], s["students"]],
                ["Train", sp["train"]["records"], sp["train"]["students"]],
                ["Test", sp["test"]["records"], sp["test"]["students"]],
            ],
        ),
        "",
        f"Sesiones por estudiante: mín {s['sessions_per_student']['min']}, media "
        f"{s['sessions_per_student']['mean']:.2f}, máx {s['sessions_per_student']['max']}.",
        "",
        f"Split por `student_id` (semilla {sp['seed']}): test = {sp['test_fraction_students']:.1%} de los estudiantes "
        f"y {sp['test_fraction_records']:.1%} de los registros. Estudiantes compartidos: {len(sp['shared_students'])}.",
        "",
        "## Distribución por perfil",
        "",
        markdown_table(
            ["Perfil", "Estudiantes", "Registros", "Media next_mission_attempts"],
            [
                [p, s["profile_distribution_students"].get(p, 0), n, _fmt(s["target_mean_by_profile"][p])]
                for p, n in s.get("profile_distribution_records", {}).items()
            ],
        ),
        "",
        "## Distribución por difficulty",
        "",
        markdown_table(
            ["difficulty", "Registros", "Media next_mission_attempts"],
            [[d, n, _fmt(s["target_mean_by_difficulty"][d])] for d, n in s["difficulty_distribution"].items()],
        ),
        "",
        "## Distribución del objetivo (next_mission_attempts)",
        "",
        markdown_table(
            ["Intentos", "Total", "Train", "Test"],
            [
                [k, n, sp["target_distribution_train"].get(k, 0), sp["target_distribution_test"].get(k, 0)]
                for k, n in s["target_distribution"].items()
            ],
        ),
        "",
        "## Estadísticas descriptivas",
        "",
        markdown_table(
            ["Variable", "count", "mean", "std", "min", "25%", "50%", "75%", "max"],
            [
                [c, *(_fmt(st[k]) for k in ["count", "mean", "std", "min", "25%", "50%", "75%", "max"])]
                for c, st in s["numeric_stats"].items()
            ],
        ),
        "",
        "## Correlación de cada feature con el objetivo",
        "",
        "Comprobación de coherencia de la simulación (análisis del dataset, no del modelo).",
        "",
        markdown_table(
            ["Feature", "Pearson", "Spearman"],
            [[c, _fmt(r["pearson"]), _fmt(r["spearman"])] for c, r in s["correlations_with_target"].items()],
        ),
        "",
        "## Efecto de la experiencia (curva de aprendizaje)",
        "",
        "Medias por tercio de las sesiones de cada estudiante (T1 = primeras, T3 = últimas).",
        "",
        markdown_table(
            ["Perfil", "accuracy T1", "accuracy T2", "accuracy T3", "intentos T1", "intentos T2", "intentos T3"],
            [
                [p, *(_fmt(s["experience"]["accuracy_by_profile_tercile"][p][t]) for t in ("T1", "T2", "T3")),
                 *(_fmt(s["experience"]["target_by_profile_tercile"][p][t]) for t in ("T1", "T2", "T3"))]
                for p in s["experience"].get("accuracy_by_profile_tercile", {})
            ],
        ),
        "",
        "A igual difficulty, media de next_mission_attempts en la primera y la segunda mitad de las sesiones:",
        "",
        markdown_table(
            ["difficulty", "1ª mitad (n)", "2ª mitad (n)"],
            [
                [d, f"{_fmt(h['first_half_mean'])} ({h['first_half_n']})",
                 f"{_fmt(h['second_half_mean'])} ({h['second_half_n']})"]
                for d, h in s["experience"]["target_by_difficulty_and_half"].items()
            ],
        ),
        "",
        "Correlación parcial de Spearman entre missions_completed y el objetivo, controlando difficulty: "
        f"{_fmt(s['experience']['partial_spearman_missions_completed_vs_target_given_difficulty'])}.",
        "",
        "Censura en 10: el objetivo se recorta a [1, 10]. Las filas con valor 10 significan "
        f"\"10 o más intentos\" ({s['target_distribution'].get('10', 0)} filas, "
        f"{s['target_distribution'].get('10', 0) / s['records']:.1%}).",
        "",
        "## Features, objetivo y columnas excluidas",
        "",
        f"- Features: {', '.join(f'`{c}`' for c in report['features'])}",
        f"- Objetivo: `{report['target']}`",
        f"- Escalado: {report['scaling']}",
        "",
        markdown_table(["Columna excluida", "Motivo"], [[f"`{c}`", m] for c, m in report["excluded_columns"].items()]),
        "",
        "## Validaciones",
        "",
        markdown_table(
            ["Comprobación", "Resultado"],
            [
                ["Orden exacto de columnas", "OK" if v["column_order_ok"] else "FALLO"],
                ["Tipos", "OK" if not v["types"] else v["types"]],
                ["Valores ausentes", "OK (0)" if not v["missing"] else v["missing"]],
                ["Rangos y coherencia", "OK (0 violaciones)" if not v["ranges"] else v["ranges"]],
                ["Filas duplicadas", v["duplicates"]["duplicate_rows"]],
                ["session_id repetidos", v["duplicates"]["duplicate_session_ids"]],
                ["Contaminación train/test por student_id", "OK (0)" if not sp["shared_students"] else sp["shared_students"]],
                ["Resultado global", "SUPERADAS" if v["passed"] else "CON ERRORES"],
            ],
        ),
    ]
    lines += _render_segments(report) + _render_separability(report.get("separability", {}))
    return "\n".join(lines)


def _render_segments(report: dict[str, Any]) -> list[str]:
    ts = report.get("target_segments")
    if not ts:
        return []
    rows = [[seg, *(f"{ts[p][seg]['n']} ({ts[p][seg]['share']:.1%})" for p in ("all", "train", "test"))]
            for seg, _, _ in SEGMENT_BINS]
    return [
        "",
        "## Segmentos del objetivo",
        "",
        markdown_table(["Segmento", "Total", "Train", "Test"], rows),
        "",
        f"Media {ts['mean']:.3f}, mediana {ts['median']:.1f}, asimetría {ts['skewness']:.3f}. Estudiantes con al menos "
        f"una sesión de 6-10 intentos: {ts['students_with_any_6_10']}; con dos o más: {ts['students_with_ge2_6_10']}.",
    ]


def _render_separability(s: dict[str, Any]) -> list[str]:
    out = ["", "## Separabilidad de los casos difíciles y techo de Bayes", ""]
    if not s.get("available"):
        return out + [f"No disponible: {s.get('reason', '?')}."]
    o = s["oracle_bayes_ceiling"]
    fc = s["feature_ceiling_train_cv"]
    out += [
        s["note"],
        "",
        "### Techo de error",
        "",
        markdown_table(
            ["Predictor", "Conjunto", "RMSE", "MAE", "R²", "AUC y≥6", "Sesgo 6-10"],
            [
                ["Oráculo E[y | latente] (techo absoluto)", k, _fmt(o[k]["rmse"]), _fmt(o[k]["mae"]), _fmt(o[k]["r2"]),
                 _fmt(o[k]["auc_ge6"]), _fmt(o[k]["segments"]["6-10"].get("bias"))]
                for k in ("all", "train", "test")
            ] + [
                ["GBR(7 features) ajustado a E[y|latente], CV", "train", _fmt(fc["rmse"]), _fmt(fc["mae"]),
                 _fmt(fc["r2"]), _fmt(fc["auc_ge6"]), _fmt(fc["segments"]["6-10"].get("bias"))],
            ],
        ),
        "",
        f"- Varianza de y: {_fmt(o['all']['var_y'])}; varianza condicional media Var[y | latente]: "
        f"{_fmt(o['all']['mean_conditional_variance'])} → {o['all']['irreducible_share_of_variance']:.1%} de la "
        "varianza es ruido irreducible del generador (ningún modelo puede explicarla).",
        f"- Las 7 features recuperan un R² de {_fmt(fc['r2_vs_latent_expectation'])} de la esperanza latente "
        "(el resto depende de la forma diaria AR(1) y de parámetros no observables).",
        "- Incluso el oráculo subestima en media el segmento 6-10: es un efecto de regresión a la media, porque esos "
        "valores incluyen ruido positivo que no es predecible.",
        f"- {fc['method']}",
        "",
        "### Features frente a casos difíciles (y ≥ 6)",
        "",
        markdown_table(
            ["Feature", "Pearson y", "Spearman y", "Pearson 1[y≥6]", "AUC y≥6", "Media 1-2", "Media 3-5", "Media 6-10"],
            [
                [f, _fmt(r["pearson_y"]), _fmt(r["spearman_y"]), _fmt(r["pearson_ge6"]), _fmt(r["auc_ge6"]),
                 *(_fmt(s["feature_separability"]["means_by_segment"][seg][f]) for seg in ("1-2", "3-5", "6-10"))]
                for f, r in s["feature_separability"]["per_feature"].items()
            ],
        ),
        "",
        "### Composición latente por segmento",
        "",
        markdown_table(
            ["Segmento", "n", "% requiere apoyo", "% errático", "Por perfil"],
            [
                [seg, c["n"], f"{c['share_needs_support']:.1%}", f"{c['share_erratic']:.1%}", c["by_profile"]]
                for seg, c in s["latent_composition"].items() if seg != "students"
            ],
        ),
        "",
        f"Estudiantes: {s['latent_composition']['students']['total']}; requieren apoyo "
        f"{s['latent_composition']['students']['needs_support']}; erráticos "
        f"{s['latent_composition']['students']['erratic']}.",
        "",
        "### Ausencia de relación determinista",
        "",
    ]
    nd = s["near_duplicate_variability"]
    out.append(
        f"Agrupando filas con features casi idénticas ({nd['binning']}): {nd['groups_ge2']} grupos con ≥ 2 filas "
        f"({nd['rows_in_groups_ge2']} filas); en el {nd['share_groups_with_varying_y']:.1%} de ellos el objetivo "
        f"varía (desviación media dentro del grupo {_fmt(nd['mean_within_group_std'])})."
    )
    return out


def run_pipeline(
    input_path: Path = ADAPTIVE_RAW,
    processed_dir: Path = ADAPTIVE_PROCESSED_DIR,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
) -> dict[str, Any]:
    """Carga, valida, divide y escribe train/test y los reportes. Devuelve el reporte."""
    df = pd.read_csv(input_path)
    validations = run_validations(df)
    if not validations["passed"]:
        raise ValueError(f"El dataset no supera las validaciones: {validations}")
    train, test = split_dataset(df)
    processed_dir.mkdir(parents=True, exist_ok=True)
    train.to_csv(processed_dir / "train.csv", index=False)
    test.to_csv(processed_dir / "test.csv", index=False)
    report = build_report(df, train, test, input_path)
    write_json(reports_dir / "adaptive_dataset_report.json", report)
    write_markdown(reports_dir / "adaptive_dataset_report.md", render_markdown(report))
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Preprocesa el dataset SINTÉTICO del motor adaptativo.")
    parser.add_argument("--input", type=Path, default=ADAPTIVE_RAW)
    parser.add_argument("--processed-dir", type=Path, default=ADAPTIVE_PROCESSED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    args = parser.parse_args(argv)
    report = run_pipeline(args.input, args.processed_dir, args.reports_dir)
    sp = report["split"]
    print(
        f"[SINTÉTICO] {report['summary']['records']} registros / {report['summary']['students']} estudiantes; "
        f"train {sp['train']['records']} ({sp['train']['students']} est.), "
        f"test {sp['test']['records']} ({sp['test']['students']} est.); "
        f"validaciones {'OK' if report['validations']['passed'] else 'CON ERRORES'}"
    )


if __name__ == "__main__":
    main()
