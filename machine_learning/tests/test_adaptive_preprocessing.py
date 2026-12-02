"""Tests del preprocesamiento del motor adaptativo (sin entrenamiento)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from machine_learning.adaptive_model import generate_dataset as gen
from machine_learning.adaptive_model import preprocessing as pp


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return gen.generate(seed=42)


@pytest.mark.parametrize(
    ("column", "value"),
    [("accuracy", 1.5), ("difficulty", 0), ("ranking_percentile", -0.1), ("next_mission_attempts", 11)],
)
def test_validate_ranges_detects_injected_values(df: pd.DataFrame, column: str, value: float) -> None:
    bad = df.copy()
    if isinstance(value, float):
        bad[column] = bad[column].astype(float)
    bad.loc[3, column] = value
    violations = pp.validate_ranges(bad)
    assert column in violations
    assert violations[column]["count"] == 1
    assert bad.loc[3, "session_id"] in violations[column]["examples"]


def test_validate_ranges_detects_incoherent_streak(df: pd.DataFrame) -> None:
    bad = df.copy()
    bad.loc[0, "current_streak"] = bad.loc[0, "missions_completed"] + 1
    assert "rule:current_streak<=missions_completed" in pp.validate_ranges(bad)


def test_detect_missing_finds_nan(df: pd.DataFrame) -> None:
    bad = df.copy()
    bad.loc[5, "accuracy"] = np.nan
    assert pp.detect_missing(bad) == {"accuracy": 1}
    assert pp.detect_missing(df) == {}


def test_detect_duplicates(df: pd.DataFrame) -> None:
    dup = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    assert pp.detect_duplicates(dup) == {"duplicate_rows": 1, "duplicate_session_ids": 1}


def test_validate_types_detects_wrong_type(df: pd.DataFrame) -> None:
    bad = df.copy()
    bad["difficulty"] = bad["difficulty"].astype(str)
    assert "difficulty" in pp.validate_types(bad)
    assert pp.validate_types(df) == {}


def test_split_features_target(df: pd.DataFrame) -> None:
    X, y = pp.split_features_target(df)
    assert list(X.columns) == pp.FEATURE_COLUMNS
    for col in ["student_id", "session_id", "profile", "is_synthetic", pp.TARGET_COLUMN]:
        assert col not in X.columns
    assert y.name == pp.TARGET_COLUMN
    pd.testing.assert_series_equal(y, df[pp.TARGET_COLUMN])
    assert set(pp.EXCLUDED_COLUMNS) | set(pp.FEATURE_COLUMNS) | {pp.TARGET_COLUMN} == set(df.columns)


def test_split_by_student_without_leakage(df: pd.DataFrame) -> None:
    train, test = pp.split_dataset(df)
    assert set(train["student_id"]).isdisjoint(set(test["student_id"]))
    assert len(train) + len(test) == len(df)
    student_frac = test["student_id"].nunique() / df["student_id"].nunique()
    record_frac = len(test) / len(df)
    assert abs(student_frac - 0.20) <= 0.07
    assert abs(record_frac - 0.20) <= 0.07


def test_pipeline_writes_outputs(tmp_path, df: pd.DataFrame) -> None:
    raw = tmp_path / "raw" / "student_performance.csv"
    gen.save(df, raw, seed=42, n_students=gen.DEFAULT_STUDENTS)
    processed, reports = tmp_path / "processed", tmp_path / "reports"
    pp.main(["--input", str(raw), "--processed-dir", str(processed), "--reports-dir", str(reports)])

    train = pd.read_csv(processed / "train.csv")
    test = pd.read_csv(processed / "test.csv")
    assert list(train.columns) == list(df.columns) == list(test.columns)
    assert len(train) + len(test) == len(df)

    report = json.loads((reports / "adaptive_dataset_report.json").read_text(encoding="utf-8"))
    assert report["data_source"] == "SYNTHETIC"
    assert report["provenance"]["seed"] == 42
    assert report["validations"]["passed"] is True
    assert report["split"]["shared_students"] == []
    assert set(report["summary"]["correlations_with_target"]) == set(pp.FEATURE_COLUMNS)
    assert report["dataset_version"] == "2.0.0"
    assert report["target_segments"]["all"]["6-10"]["n"] >= 150
    sep = report["separability"]
    assert sep["available"] is True
    assert 0 < sep["oracle_bayes_ceiling"]["all"]["r2"] < 1
    # el techo con features observables no supera al oráculo latente
    assert sep["feature_ceiling_train_cv"]["r2"] <= sep["oracle_bayes_ceiling"]["train"]["r2"]
    md = (reports / "adaptive_dataset_report.md").read_text(encoding="utf-8")
    assert "DATOS SINTÉTICOS" in md and "techo de Bayes" in md and "Cambios del generador v2" in md


def test_default_report_dir_is_versioned() -> None:
    """El reporte del dataset v2 va a reports/versions/adaptive/2.0.0/, nunca a la raíz de reports/."""
    from machine_learning.common.paths import REPORTS_DIR

    assert pp.DEFAULT_REPORTS_DIR == REPORTS_DIR / "versions" / "adaptive" / "2.0.0"


def test_separability_unavailable_if_csv_differs(df: pd.DataFrame) -> None:
    train, test = pp.split_dataset(df)
    tampered = df.copy()
    tampered.loc[0, pp.TARGET_COLUMN] = 10 if tampered.loc[0, pp.TARGET_COLUMN] != 10 else 1
    prov = {"generator_version": "2.0.0", "seed": 42, "students": gen.DEFAULT_STUDENTS}
    assert pp.separability_from_generator(tampered, train, test, prov)["available"] is False


def test_pipeline_rejects_invalid_data(tmp_path, df: pd.DataFrame) -> None:
    bad = df.copy()
    bad["accuracy"] = bad["accuracy"].astype(float)
    bad.loc[0, "accuracy"] = 1.5
    raw = tmp_path / "bad.csv"
    bad.to_csv(raw, index=False)
    with pytest.raises(ValueError):
        pp.run_pipeline(raw, tmp_path / "p", tmp_path / "r")
