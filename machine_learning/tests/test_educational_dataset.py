"""Tests del dataset crudo del motor educativo (commands.csv)."""

from __future__ import annotations

import pandas as pd
import pytest

from machine_learning.common.paths import EDUCATIONAL_RAW
from machine_learning.educational_model.build_dataset import build_rows
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    REQUIRED_COLUMNS,
    VALID_SOURCES,
    normalize_text,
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


def test_build_dataset_is_deterministic_and_matches_csv(raw: pd.DataFrame) -> None:
    rows = build_rows()
    assert rows == build_rows()
    assert pd.DataFrame(rows).equals(raw.astype(str))
