"""Escritura de reportes de calidad (JSON + Markdown) y utilidades de descripción.

Los reportes se guardan en ``machine_learning/reports/`` para que el Laboratorio IA
de RootQuest pueda consumirlos en fases posteriores. Solo contienen datos medidos
sobre los datasets: nunca métricas de modelos que no se han entrenado.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _to_builtin(value: Any) -> Any:
    """Convierte tipos de numpy/pandas a tipos JSON nativos."""
    if isinstance(value, dict):
        return {str(k): _to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_builtin(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        value = float(value)
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 6)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def write_json(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_to_builtin(data), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_markdown(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8")
    return path


def value_counts(series: pd.Series) -> dict[str, int]:
    """Conteo ordenado por etiqueta (determinista)."""
    return {str(k): int(v) for k, v in series.value_counts().sort_index().items()}


def missing_values(df: pd.DataFrame) -> dict[str, int]:
    return {col: int(n) for col, n in df.isna().sum().items()}


def describe_numeric(df: pd.DataFrame, columns: list[str]) -> dict[str, dict[str, float]]:
    """count, mean, std, min, 25%, 50%, 75%, max por columna."""
    desc = df[columns].describe().T
    return {col: {stat: float(desc.loc[col, stat]) for stat in desc.columns} for col in desc.index}


def markdown_table(headers: list[str], rows: list[list[Any]]) -> str:
    head = "| " + " | ".join(headers) + " |"
    sep = "|" + "|".join("---" for _ in headers) + "|"
    body = ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join([head, sep, *body])
