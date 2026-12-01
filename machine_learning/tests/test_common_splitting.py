"""Tests de las utilidades compartidas de división train/test."""

from __future__ import annotations

import pandas as pd
import pytest

from machine_learning.common.splitting import (
    assert_no_group_leakage,
    group_split,
    shared_groups,
    stratified_group_split,
)


@pytest.fixture
def grouped_df() -> pd.DataFrame:
    rows = []
    for label in ("a", "b", "c", "d"):
        for g in range(10):
            for k in range(3):
                rows.append({"label": label, "group": f"{label}_g{g}", "value": k})
    return pd.DataFrame(rows)


def test_stratified_group_split_no_leakage_and_all_labels(grouped_df: pd.DataFrame) -> None:
    train, test = stratified_group_split(grouped_df, "label", "group")
    assert shared_groups(train, test, "group") == set()
    assert set(test["label"]) == set(grouped_df["label"])
    assert len(train) + len(test) == len(grouped_df)
    assert 0.15 <= len(test) / len(grouped_df) <= 0.25


def test_stratified_group_split_is_reproducible(grouped_df: pd.DataFrame) -> None:
    a_train, a_test = stratified_group_split(grouped_df, "label", "group", seed=7)
    b_train, b_test = stratified_group_split(grouped_df, "label", "group", seed=7)
    pd.testing.assert_frame_equal(a_test, b_test)
    pd.testing.assert_frame_equal(a_train, b_train)


def test_group_split_no_leakage(grouped_df: pd.DataFrame) -> None:
    train, test = group_split(grouped_df, "group")
    assert shared_groups(train, test, "group") == set()
    assert len(train) + len(test) == len(grouped_df)


def test_assert_no_group_leakage_detects_overlap() -> None:
    train = pd.DataFrame({"group": ["x", "y"]})
    test = pd.DataFrame({"group": ["y", "z"]})
    with pytest.raises(ValueError, match="Contaminación"):
        assert_no_group_leakage(train, test, "group")


@pytest.mark.parametrize("bad", [0, 1, -0.1, 1.5])
def test_invalid_test_size_rejected(grouped_df: pd.DataFrame, bad: float) -> None:
    with pytest.raises(ValueError):
        group_split(grouped_df, "group", test_size=bad)
    with pytest.raises(ValueError):
        stratified_group_split(grouped_df, "label", "group", test_size=bad)
