"""Tests del dataset crudo del motor educativo (commands.csv)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from itertools import combinations

import pandas as pd
import pytest

from machine_learning.common.paths import EDUCATIONAL_RAW
from machine_learning.educational_model.build_dataset import build_rows
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    REQUIRED_COLUMNS,
    VALID_SOURCES,
    normalize_text,
    split_dataset,
    validate_dataset,
)


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    assert EDUCATIONAL_RAW.exists(), f"No existe {EDUCATIONAL_RAW}"
    return pd.read_csv(EDUCATIONAL_RAW, encoding="utf-8")


def test_csv_exists_with_exact_columns_and_min_rows(raw: pd.DataFrame) -> None:
    assert list(raw.columns) == list(REQUIRED_COLUMNS)
    assert len(raw) >= 200


def test_no_empty_texts(raw: pd.DataFrame) -> None:
    assert raw["text"].notna().all()
    assert (raw["text"].astype(str).str.strip() != "").all()


def test_intents_balanced(raw: pd.DataFrame) -> None:
    counts = raw["intent"].value_counts()
    assert set(counts.index) == set(INTENT_TO_COMMAND)
    assert counts.max() - counts.min() <= 1


def test_intent_command_mapping(raw: pd.DataFrame) -> None:
    assert (raw["command"] == raw["intent"].map(INTENT_TO_COMMAND)).all()


def test_ids_unique_and_sources_documented(raw: pd.DataFrame) -> None:
    assert raw["id"].is_unique
    assert set(raw["source"]) <= VALID_SOURCES


def test_enough_groups_per_intent_and_single_intent_per_group(raw: pd.DataFrame) -> None:
    assert (raw.groupby("intent")["group_id"].nunique() >= 8).all()
    assert (raw.groupby("group_id")["intent"].nunique() == 1).all()


def test_no_normalized_duplicates(raw: pd.DataFrame) -> None:
    assert not raw["text"].map(normalize_text).duplicated().any()


def test_dataset_passes_validation(raw: pd.DataFrame) -> None:
    result = validate_dataset(raw)
    assert result.is_valid, result.errors
    assert result.warnings == []


# Umbrales de casi-duplicado (sobre text_normalized). Calibrados tras la limpieza
# de la Fase 2: el par train/test más parecido tiene ratio 0.781 y Jaccard 0.625
# (dos frases distintas de listar_archivos que comparten "que hay en esta
# carpeta"). Con 0.85 / 0.8 queda margen para frases que comparten estructura
# legítimamente, y cualquier pareja que solo cambie un nombre de archivo o una
# palabra en una frase corta (p. ej. "borrar archivo datos.csv" frente a
# "borrar archivo notas.csv": ratio 0.875) los superaría.
MAX_TRAIN_TEST_RATIO = 0.85
MAX_TRAIN_TEST_JACCARD = 0.8


def _similarity(a: str, b: str) -> tuple[float, float]:
    sa, sb = set(a.split()), set(b.split())
    return SequenceMatcher(None, a, b).ratio(), len(sa & sb) / len(sa | sb)


def test_no_near_duplicates_between_train_and_test(raw: pd.DataFrame) -> None:
    train, test = split_dataset(raw)
    train_norm = train["text"].map(normalize_text).tolist()
    offending = []
    for t in test["text"].map(normalize_text):
        for r in train_norm:
            ratio, jac = _similarity(t, r)
            if ratio >= MAX_TRAIN_TEST_RATIO or jac >= MAX_TRAIN_TEST_JACCARD:
                offending.append((round(ratio, 3), round(jac, 3), t, r))
    assert not offending, offending


def test_no_near_duplicates_across_groups_of_same_intent(raw: pd.DataFrame) -> None:
    """Protege también los pliegues de CV: dos grupos de un intent no son la misma frase."""
    df = raw.assign(norm=raw["text"].map(normalize_text))
    offending = []
    for _, sub in df.groupby("intent"):
        for a, b in combinations(sub.itertuples(), 2):
            if a.group_id == b.group_id:
                continue
            ratio, jac = _similarity(a.norm, b.norm)
            if ratio >= MAX_TRAIN_TEST_RATIO or jac >= MAX_TRAIN_TEST_JACCARD:
                offending.append((round(ratio, 3), round(jac, 3), a.norm, b.norm))
    assert not offending, offending


def test_synthetic_variants_have_no_artificial_doubled_letters(raw: pd.DataFrame) -> None:
    """Errores tipo "documeento": la variante no introduce letras duplicadas nuevas."""
    doubled = re.compile(r"([a-zñ])\1")
    bases = raw[raw["source"] == "manual"].set_index("group_id")["text"]
    for row in raw[raw["source"] == "synthetic_variation"].itertuples():
        base_pairs = {m.group(0) for m in doubled.finditer(normalize_text(bases[row.group_id]))}
        new_pairs = {m.group(0) for m in doubled.finditer(normalize_text(row.text))} - base_pairs
        assert not new_pairs, (row.text, new_pairs)


def test_build_dataset_is_deterministic_and_matches_csv(raw: pd.DataFrame) -> None:
    rows = build_rows()
    assert rows == build_rows()
    assert pd.DataFrame(rows).equals(raw.astype(str))
