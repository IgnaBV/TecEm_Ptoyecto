"""Tests del dataset crudo del motor educativo v2 (commands.csv, Fase 3.1)."""

from __future__ import annotations

import re

import pandas as pd
import pytest

from machine_learning.common.paths import EDUCATIONAL_ABSTENTION_DIR, EDUCATIONAL_RAW
from machine_learning.educational_model.abstention import REASONS
from machine_learning.educational_model.build_dataset import SOURCE_FILE, build_rows, load_base_phrases
from machine_learning.educational_model.preprocessing import (
    INTENT_TO_COMMAND,
    NEAR_DUPLICATE_THRESHOLD,
    REQUIRED_COLUMNS,
    SOURCES_V2,
    V1_TEST_FILE,
    near_duplicate_pairs,
    normalize_text,
    split_dataset,
    validate_dataset,
)

V2_COLUMNS = [*REQUIRED_COLUMNS, "base_id"]
OOD_V2 = EDUCATIONAL_ABSTENTION_DIR / "ood_calibration_v2.csv"
OOD_CATEGORIES = {"out_of_domain", "ambiguous", "negative", "multi_intent", "unsupported", "invalid"}


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    assert EDUCATIONAL_RAW.exists(), f"No existe {EDUCATIONAL_RAW}"
    return pd.read_csv(EDUCATIONAL_RAW, encoding="utf-8")


# --------------------------------------------------------------------------- estructura y calidad


def test_csv_has_v2_columns_and_min_rows(raw: pd.DataFrame) -> None:
    assert list(raw.columns) == V2_COLUMNS
    assert len(raw) >= 1200


def test_no_empty_texts(raw: pd.DataFrame) -> None:
    assert raw["text"].notna().all()
    assert (raw["text"].astype(str).str.strip() != "").all()


def test_no_exact_or_normalized_duplicates(raw: pd.DataFrame) -> None:
    assert not raw["text"].duplicated().any()
    assert not raw["text"].map(normalize_text).duplicated().any()


def test_intents_balanced_between_110_and_130(raw: pd.DataFrame) -> None:
    counts = raw["intent"].value_counts()
    assert set(counts.index) == set(INTENT_TO_COMMAND)
    assert counts.between(110, 130).all(), counts.to_dict()


def test_intent_command_mapping(raw: pd.DataFrame) -> None:
    assert (raw["command"] == raw["intent"].map(INTENT_TO_COMMAND)).all()


def test_ids_unique_and_sources_are_v2(raw: pd.DataFrame) -> None:
    assert raw["id"].is_unique
    assert set(raw["source"]) == SOURCES_V2


def test_dataset_passes_validation(raw: pd.DataFrame) -> None:
    result = validate_dataset(raw)
    assert result.is_valid, result.errors
    assert result.warnings == []


# --------------------------------------------------------------------------- bases y grupos


def test_at_least_600_bases_and_60_per_intent(raw: pd.DataFrame) -> None:
    bases = raw[raw["source"] == "authored_base"]
    assert len(bases) >= 600
    assert (bases["intent"].value_counts() >= 60).all()
    assert bases["base_id"].is_unique


def test_most_rows_are_bases(raw: pd.DataFrame) -> None:
    """La diversidad viene sobre todo de las bases, no de las variantes."""
    assert (raw["source"] == "authored_base").mean() > 0.5


def test_groups_bases_and_variants_are_consistent(raw: pd.DataFrame) -> None:
    assert (raw.groupby("group_id")["intent"].nunique() == 1).all()
    assert (raw.groupby("group_id")["base_id"].nunique() == 1).all()
    per_group = raw.groupby("group_id")["source"].value_counts().unstack(fill_value=0)
    assert (per_group["authored_base"] == 1).all()
    assert (per_group.get("authored_variant", 0) <= 1).all()


def test_source_file_matches_bases(raw: pd.DataFrame) -> None:
    phrases = load_base_phrases(SOURCE_FILE)
    authored = {p for items in phrases.values() for p in items}
    assert set(raw.loc[raw["source"] == "authored_base", "text"]) <= authored


def test_variants_do_not_introduce_doubled_letters(raw: pd.DataFrame) -> None:
    """Errores tipo "documeento": las variantes no añaden letras dobles en palabras (no en nombres)."""
    doubled = re.compile(r"([a-zñ])\1")

    def pairs(text: str) -> set[str]:
        words = [w for w in normalize_text(text).split() if re.fullmatch(r"[a-zñ]+", w)]
        return {m.group(0) for w in words for m in doubled.finditer(w)}

    bases = raw[raw["source"] == "authored_base"].set_index("base_id")["text"]
    for row in raw[raw["source"] == "authored_variant"].itertuples():
        new = pairs(row.text) - pairs(bases[row.base_id])
        assert not new, (row.id, new)


# --------------------------------------------------------------------------- fugas


def test_no_near_duplicates_with_v1_test(raw: pd.DataFrame) -> None:
    v1_test = pd.read_csv(V1_TEST_FILE, encoding="utf-8")
    pairs = near_duplicate_pairs(raw["text"], v1_test["text"], NEAR_DUPLICATE_THRESHOLD)
    assert pairs == [], f"{len(pairs)} casi-duplicados con el test v1"


def test_no_near_duplicates_across_groups(raw: pd.DataFrame) -> None:
    """Dos grupos distintos no son la misma frase (protege el split y los pliegues de CV)."""
    pairs = near_duplicate_pairs(raw["text"], None, NEAR_DUPLICATE_THRESHOLD)
    groups = raw["group_id"].to_numpy()
    offending = [(raw["id"][i], raw["id"][j], s) for i, j, s in pairs if groups[i] != groups[j]]
    assert not offending, offending[:10]


def test_split_has_no_shared_groups_or_near_duplicates(raw: pd.DataFrame) -> None:
    train, test = split_dataset(raw)
    assert not set(train["group_id"]) & set(test["group_id"])
    assert near_duplicate_pairs(test["text"], train["text"], NEAR_DUPLICATE_THRESHOLD) == []


def test_build_dataset_is_deterministic_and_matches_csv(raw: pd.DataFrame) -> None:
    rows = build_rows()
    assert rows == build_rows()
    assert pd.DataFrame(rows).equals(raw.astype(str))


# --------------------------------------------------------------------------- calibración OOD v2


def test_ood_calibration_v2() -> None:
    ood = pd.read_csv(OOD_V2, encoding="utf-8", keep_default_na=False)
    assert list(ood.columns) == ["id", "text", "expected_reason", "category", "source"]
    assert len(ood) >= 120
    assert ood["id"].is_unique and ood["text"].is_unique
    assert set(ood["category"]) == OOD_CATEGORIES
    assert set(ood["expected_reason"]) <= set(REASONS)
    raw = pd.read_csv(EDUCATIONAL_RAW, encoding="utf-8")
    assert near_duplicate_pairs(ood["text"], raw["text"], NEAR_DUPLICATE_THRESHOLD) == []


def test_v1_abstention_files_kept() -> None:
    for name in ("ood_calibration.csv", "ood_evaluation.csv"):
        assert (EDUCATIONAL_ABSTENTION_DIR / name).is_file()
