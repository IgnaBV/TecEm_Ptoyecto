"""Tests del generador v2 de DATOS SINTÉTICOS del motor adaptativo (Fase 3.1)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import r2_score

from machine_learning.adaptive_model import generate_dataset as gen
from machine_learning.adaptive_model import preprocessing as pp
from machine_learning.adaptive_model import separability as sep

TARGET = "next_mission_attempts"


@pytest.fixture(scope="module")
def generated() -> tuple[pd.DataFrame, pd.DataFrame]:
    return gen.generate_with_latent(seed=42)


@pytest.fixture(scope="module")
def df(generated) -> pd.DataFrame:
    return generated[0]


# ---------------------------------------------------------------------------
# Tamaño, esquema y determinismo
# ---------------------------------------------------------------------------
def test_same_seed_is_reproducible(df: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(df, gen.generate(seed=42))


def test_latent_is_reproducible_and_aligned(generated) -> None:
    df, latent = generated
    _, latent2 = gen.generate_with_latent(seed=42)
    pd.testing.assert_frame_equal(latent, latent2)
    assert (latent["session_id"].to_numpy() == df["session_id"].to_numpy()).all()
    assert not set(gen.LATENT_COLUMNS) - {"session_id"} & set(df.columns)  # el latente nunca está en el CSV


def test_different_seed_differs(df: pd.DataFrame) -> None:
    other = gen.generate(seed=7)
    assert not (len(other) == len(df) and other.equals(df))


def test_v2_minimum_size_students_and_profiles(df: pd.DataFrame) -> None:
    assert len(df) >= 3000
    assert df["student_id"].nunique() >= 300
    profiles = df.drop_duplicates("student_id")["profile"].value_counts()
    assert set(profiles.index) == {"principiante", "intermedio", "avanzado"}
    assert profiles.min() >= 50


def test_exact_column_order_and_synthetic_flag(df: pd.DataFrame) -> None:
    assert list(df.columns) == gen.COLUMNS + ["profile", "is_synthetic"]
    assert df["is_synthetic"].all()


def test_v2_segment_minimums(df: pd.DataFrame) -> None:
    """Hay suficientes casos difíciles (6-10) y repartidos entre estudiantes y perfiles."""
    y = df[TARGET]
    assert ((y >= 1) & (y <= 2)).sum() >= 1000
    assert ((y >= 3) & (y <= 5)).sum() >= 400
    hard = df[y >= 6]
    assert len(hard) >= 150
    assert 0.04 <= len(hard) / len(df) <= 0.15  # cola plausible, no forzada
    assert hard["student_id"].nunique() >= 80
    assert hard["profile"].nunique() == 3


def test_sessions_per_student_vary(df: pd.DataFrame) -> None:
    sizes = df.groupby("student_id").size()
    assert sizes.min() >= gen.MIN_SESSIONS and sizes.max() <= gen.MAX_SESSIONS
    assert sizes.nunique() > 1


def test_generated_data_passes_all_validations(df: pd.DataFrame) -> None:
    result = pp.run_validations(df)
    assert result["types"] == {} and result["missing"] == {} and result["ranges"] == {}
    assert result["duplicates"] == {"duplicate_rows": 0, "duplicate_session_ids": 0}
    assert result["passed"]


# ---------------------------------------------------------------------------
# Coherencia temporal y del proceso
# ---------------------------------------------------------------------------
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
    expected = (cur["average_attempts"] * cur["missions_completed"] + cur[TARGET]) / (cur["missions_completed"] + 1)
    assert np.allclose(nxt.loc[mask, "average_attempts"], expected, atol=0.01)
    assert (nxt.loc[mask, "missions_completed"] == cur["missions_completed"] + 1).all()


def test_attempts_grow_with_difficulty(df: pd.DataFrame) -> None:
    means = df.groupby("difficulty")[TARGET].mean()
    assert list(means.index) == [1, 2, 3, 4, 5]
    assert means.is_monotonic_increasing


def test_beginners_need_more_attempts_than_advanced(df: pd.DataFrame) -> None:
    means = df.groupby("profile")[TARGET].mean()
    assert means["principiante"] > means["intermedio"] > means["avanzado"]


def test_experience_reduces_attempts_at_equal_difficulty(df: pd.DataFrame) -> None:
    halves = df.assign(half=pp.session_position(df, 2))
    checked = 0
    for _, group in halves.groupby("difficulty"):
        first = group.loc[group["half"] == 0, TARGET]
        second = group.loc[group["half"] == 1, TARGET]
        if len(first) >= 30 and len(second) >= 30:
            assert second.mean() <= first.mean()
            checked += 1
    assert checked >= 4


def test_partial_spearman_experience_is_negative(df: pd.DataFrame) -> None:
    assert pp.partial_spearman(df, "missions_completed", TARGET, "difficulty") < 0


def test_accuracy_improves_over_time(df: pd.DataFrame) -> None:
    terciles = df.assign(t=pp.session_position(df, 3)).groupby(["profile", "t"])["accuracy"].mean()
    for profile in gen.PROFILE_PROPORTIONS:
        assert terciles[(profile, 2)] > terciles[(profile, 0)]


def test_hard_cases_have_distinguishable_history(df: pd.DataFrame) -> None:
    """Las filas 6-10 tienen, en media, peor historial observable (sin ser una regla determinista)."""
    hard, easy = df[df[TARGET] >= 6], df[df[TARGET] <= 2]
    assert hard["average_attempts"].mean() > easy["average_attempts"].mean()
    assert hard["accuracy"].mean() < easy["accuracy"].mean()
    assert hard["average_time_seconds"].mean() > easy["average_time_seconds"].mean()


def test_support_and_erratic_students_exist(generated) -> None:
    df, latent = generated
    comp = sep.latent_composition(df, latent)
    assert comp["students"]["needs_support"] >= 20
    assert comp["students"]["erratic"] >= 20
    # los que requieren apoyo están sobrerrepresentados en 6-10, pero no lo son todo
    assert comp["6-10"]["share_needs_support"] > comp["1-2"]["share_needs_support"]
    assert comp["6-10"]["share_needs_support"] < 0.9


# ---------------------------------------------------------------------------
# Ausencia de relación determinista
# ---------------------------------------------------------------------------
def test_target_is_random_given_latent_state(generated) -> None:
    df, latent = generated
    # La varianza condicional dado el estado latente COMPLETO es sustancial.
    assert latent["conditional_variance"].mean() > 0.25 * df[TARGET].var()
    oracle_r2 = r2_score(df[TARGET], latent["expected_attempts"])
    assert 0.2 < oracle_r2 < 0.8


def test_flexible_model_cannot_reach_r2_one(df: pd.DataFrame) -> None:
    """Ni siquiera ajustado y evaluado sobre los mismos datos (in-sample) llega a R² ≈ 1."""
    feats = pp.FEATURE_COLUMNS
    m = GradientBoostingRegressor(n_estimators=300, max_depth=4, random_state=0).fit(df[feats], df[TARGET])
    assert r2_score(df[TARGET], m.predict(df[feats])) < 0.8


def test_near_identical_features_have_different_targets(df: pd.DataFrame) -> None:
    nd = sep.near_duplicate_variability(df)
    assert nd["groups_ge2"] >= 100
    assert nd["share_groups_with_varying_y"] > 0.5
    assert nd["mean_within_group_std"] > 0.5


def test_clipped_moments_are_exact() -> None:
    mean, var = gen.clipped_moments(extra_mean=1e-9, dispersion=5.0)
    assert mean == pytest.approx(1.0, abs=1e-6) and var == pytest.approx(0.0, abs=1e-6)
    mean_hi, _ = gen.clipped_moments(extra_mean=1e6, dispersion=5.0)
    assert mean_hi == pytest.approx(10.0, abs=1e-3)  # censura en 10


def test_cli_writes_csv_and_metadata(tmp_path) -> None:
    out = tmp_path / "raw.csv"
    gen.main(["--seed", "3", "--students", "55", "--output", str(out)])
    loaded = pd.read_csv(out)
    assert loaded["student_id"].nunique() == 55
    meta = gen.metadata_path(out)
    assert meta.exists() and '"generator_version": "2.0.0"' in meta.read_text(encoding="utf-8")
