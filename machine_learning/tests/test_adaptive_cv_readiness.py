"""Comprobaciones previas a la Fase 3 del dataset adaptativo.

Verifica que el conjunto de entrenamiento admite ``GroupKFold`` con 5 particiones
por ``student_id`` y que cada partición contiene ejemplos de estudiantes con
dificultades, sin necesidad de rebalancear el dataset.
"""

from __future__ import annotations

import pandas as pd
import pytest
from sklearn.model_selection import GroupKFold

from machine_learning.adaptive_model import generate_dataset as gen
from machine_learning.adaptive_model import preprocessing as pp

N_SPLITS = 5
STRUGGLE_THRESHOLD = 4  # intentos a partir de los que se considera "con dificultades"


@pytest.fixture(scope="module")
def train() -> pd.DataFrame:
    train_df, _ = pp.split_dataset(gen.generate(seed=42))
    return train_df


def test_enough_students_for_group_kfold(train: pd.DataFrame) -> None:
    # Al menos 5 estudiantes por partición de validación.
    assert train["student_id"].nunique() >= N_SPLITS * 5


def test_group_kfold_folds_are_clean_and_representative(train: pd.DataFrame) -> None:
    folds = list(GroupKFold(n_splits=N_SPLITS).split(train, groups=train["student_id"]))
    assert len(folds) == N_SPLITS
    for fit_idx, val_idx in folds:
        fit, val = train.iloc[fit_idx], train.iloc[val_idx]
        assert set(fit["student_id"]).isdisjoint(val["student_id"])
        # Cada validación contiene casos con dificultades y casos fáciles.
        assert (val[pp.TARGET_COLUMN] >= STRUGGLE_THRESHOLD).sum() >= 10
        assert (val[pp.TARGET_COLUMN] == 1).sum() >= 10
        # v2: cada validación tiene casos 6-10 suficientes para medir el sesgo de ese segmento.
        assert (val[pp.TARGET_COLUMN] >= 6).sum() >= 15


def test_struggling_examples_are_represented() -> None:
    df = gen.generate(seed=42)
    y = df[pp.TARGET_COLUMN]
    assert (y >= STRUGGLE_THRESHOLD).mean() >= 0.10
    # Las dificultades no se concentran en un solo perfil.
    assert df.loc[y >= STRUGGLE_THRESHOLD, "profile"].nunique() == 3
