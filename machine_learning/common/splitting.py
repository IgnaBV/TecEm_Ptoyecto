"""División train/test sin contaminación entre grupos.

Ambos motores dividen por grupos:
- Motor educativo: ``group_id`` (frases derivadas de la misma plantilla) con
  estratificación por ``intent``.
- Motor adaptativo: ``student_id`` (todas las sesiones de un estudiante quedan
  en el mismo conjunto).
"""

from __future__ import annotations

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, StratifiedGroupKFold

DEFAULT_SEED = 42
DEFAULT_TEST_SIZE = 0.2


def stratified_group_split(
    df: pd.DataFrame,
    label_col: str,
    group_col: str,
    test_size: float = DEFAULT_TEST_SIZE,
    seed: int = DEFAULT_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Divide manteniendo la proporción de etiquetas y sin repartir grupos.

    Usa ``StratifiedGroupKFold`` con ``n_splits = round(1 / test_size)`` y toma
    el primer pliegue como conjunto de prueba (≈ ``test_size``).
    """
    if not 0 < test_size < 1:
        raise ValueError("test_size debe estar entre 0 y 1")
    n_splits = max(2, round(1 / test_size))
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    train_idx, test_idx = next(splitter.split(df, y=df[label_col], groups=df[group_col]))
    return df.iloc[train_idx].reset_index(drop=True), df.iloc[test_idx].reset_index(drop=True)


def group_split(
    df: pd.DataFrame,
    group_col: str,
    test_size: float = DEFAULT_TEST_SIZE,
    seed: int = DEFAULT_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Divide por grupos (``test_size`` es la fracción de grupos en prueba)."""
    if not 0 < test_size < 1:
        raise ValueError("test_size debe estar entre 0 y 1")
    splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(splitter.split(df, groups=df[group_col]))
    return df.iloc[train_idx].reset_index(drop=True), df.iloc[test_idx].reset_index(drop=True)


def shared_groups(train: pd.DataFrame, test: pd.DataFrame, group_col: str) -> set[object]:
    """Grupos presentes en ambos conjuntos (debe ser vacío)."""
    return set(train[group_col]).intersection(set(test[group_col]))


def assert_no_group_leakage(train: pd.DataFrame, test: pd.DataFrame, group_col: str) -> None:
    leaked = shared_groups(train, test, group_col)
    if leaked:
        raise ValueError(f"Contaminación train/test en '{group_col}': {sorted(map(str, leaked))[:10]}")
