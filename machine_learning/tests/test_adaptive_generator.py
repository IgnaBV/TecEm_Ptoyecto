"""Tests del generador de DATOS SINTÉTICOS del motor adaptativo."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from machine_learning.adaptive_model import generate_dataset as gen
from machine_learning.adaptive_model import preprocessing as pp


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return gen.generate(seed=42)


def test_same_seed_is_reproducible(df: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(df, gen.generate(seed=42))


def test_different_seed_differs(df: pd.DataFrame) -> None:
    other = gen.generate(seed=7)
    assert not (len(other) == len(df) and other.equals(df))


def test_size_and_exact_column_order(df: pd.DataFrame) -> None:
    assert len(df) >= 500
    assert df["student_id"].nunique() >= 50
    assert list(df.columns[: len(gen.COLUMNS)]) == gen.COLUMNS
    assert list(df.columns) == gen.COLUMNS + ["profile", "is_synthetic"]
    assert df["is_synthetic"].all()


def test_sessions_per_student_vary(df: pd.DataFrame) -> None:
    sizes = df.groupby("student_id").size()
    assert sizes.min() >= gen.MIN_SESSIONS and sizes.max() <= gen.MAX_SESSIONS
    assert sizes.nunique() > 1


def test_generated_data_passes_all_validations(df: pd.DataFrame) -> None:
    result = pp.run_validations(df)
    assert result["types"] == {}
    assert result["missing"] == {}
    assert result["ranges"] == {}
    assert result["duplicates"] == {"duplicate_rows": 0, "duplicate_session_ids": 0}
    assert result["passed"]


def test_temporal_coherence(df: pd.DataFrame) -> None:
    ordered = df.sort_values(["student_id", "session_id"])
    assert (ordered.groupby("student_id")["missions_completed"].diff().dropna() >= 0).all()
    assert (df["current_streak"] <= df["missions_completed"]).all()
    assert np.allclose(df["progress_rate"], df["missions_completed"] / gen.TOTAL_MISSIONS, atol=1e-3)


def test_history_incorporates_previous_session(df: pd.DataFrame) -> None:
    """average_attempts(t+1) se obtiene actualizando average_attempts(t) con el objetivo de t."""
    ordered = df.sort_values(["student_id", "session_id"]).reset_index(drop=True)
    nxt = ordered.groupby("student_id").shift(-1)
    mask = nxt["missions_completed"].notna()
    cur = ordered[mask]
    expected = (cur["average_attempts"] * cur["missions_completed"] + cur["next_mission_attempts"]) / (
        cur["missions_completed"] + 1
    )
    assert np.allclose(nxt.loc[mask, "average_attempts"], expected, atol=0.01)
    assert (nxt.loc[mask, "missions_completed"] == cur["missions_completed"] + 1).all()


def test_target_is_not_deterministic(df: pd.DataFrame) -> None:
    # Filas con mismas features observables pueden tener objetivos distintos: hay ruido.
    assert df.groupby(["difficulty", "profile"])["next_mission_attempts"].nunique().max() > 1


def test_attempts_grow_with_difficulty(df: pd.DataFrame) -> None:
    means = df.groupby("difficulty")["next_mission_attempts"].mean()
    assert means[5] > means[1]


def test_beginners_need_more_attempts_than_advanced(df: pd.DataFrame) -> None:
    means = df.groupby("profile")["next_mission_attempts"].mean()
    assert means["principiante"] > means["intermedio"] > means["avanzado"]


def test_experience_reduces_attempts_at_equal_difficulty(df: pd.DataFrame) -> None:
    """A igual difficulty (n >= 30 en ambas mitades), la 2ª mitad de sesiones necesita <= intentos."""
    halves = df.assign(half=pp.session_position(df, 2))
    checked = 0
    for _, group in halves.groupby("difficulty"):
        first = group.loc[group["half"] == 0, "next_mission_attempts"]
        second = group.loc[group["half"] == 1, "next_mission_attempts"]
        if len(first) >= 30 and len(second) >= 30:
            assert second.mean() <= first.mean()
            checked += 1
    assert checked >= 2


def test_partial_spearman_experience_is_negative(df: pd.DataFrame) -> None:
    assert pp.partial_spearman(df, "missions_completed", "next_mission_attempts", "difficulty") < 0


def test_accuracy_improves_over_time(df: pd.DataFrame) -> None:
    terciles = df.assign(t=pp.session_position(df, 3)).groupby(["profile", "t"])["accuracy"].mean()
    for profile in gen.PROFILE_PROPORTIONS:
        assert terciles[(profile, 2)] > terciles[(profile, 0)]
    gain = {p: terciles[(p, 2)] - terciles[(p, 0)] for p in gen.PROFILE_PROPORTIONS}
    assert gain["principiante"] > gain["avanzado"]


def test_cli_writes_csv_and_metadata(tmp_path) -> None:
    out = tmp_path / "raw.csv"
    gen.main(["--seed", "3", "--students", "55", "--output", str(out)])
    loaded = pd.read_csv(out)
    assert loaded["student_id"].nunique() == 55
    assert gen.metadata_path(out).exists()
