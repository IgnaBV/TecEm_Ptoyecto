"""Caracteristicas del modelo adaptativo (docs/CONTRACT_PHASE6.md §8.2).

No se ejecuta el modelo: solo se comprueban las entradas que se le daria.
"""

from __future__ import annotations

import json

from app.core.config import BACKEND_DIR
from app.models.mission import Mission
from app.services.progress import adaptive_features
from app.services.progress.adaptive_features import (
    COMPATIBILITY,
    FEATURE_NAMES,
    compute_features,
    read_model_version,
)
from tests.progress_support import at, make_attempt, make_user, open_db

REAL_MODELS_DIR = BACKEND_DIR.parent / "machine_learning" / "trained_models"


def test_new_student_is_not_ready() -> None:
    with open_db() as db:
        user = make_user(db)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m01-primera-terminal")
        assert report.ready is False
        assert report.reason == "insufficient_history"
        assert report.features["missions_completed"] == 0
        assert report.features["accuracy"] is None
        assert report.features["average_attempts"] is None
        assert report.features["average_time_seconds"] is None
        assert report.features["current_streak"] == 0
        assert report.features["progress_rate"] == 0.0


def test_values_from_real_history() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", attempt_number=1,
                     started_at=at(0), ended_at=at(1), commands_total=4, commands_success=3)
        make_attempt(db, user.id, "m02-explorador", attempt_number=1, status="abandoned",
                     started_at=at(1, 30), ended_at=at(1, 45))
        make_attempt(db, user.id, "m02-explorador", attempt_number=2,
                     started_at=at(2), ended_at=at(3), commands_total=6, commands_success=6)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m03-navegacion")
        difficulty = db.get(Mission, "m03-navegacion").difficulty

        assert report.ready is True
        assert report.reason is None
        assert report.features == {
            "missions_completed": 2,
            "accuracy": 0.9,
            "average_attempts": 1.5,
            "average_time_seconds": 3600.0,
            "current_streak": 0,
            "difficulty": difficulty,
            "progress_rate": round(2 / 12, 4),
        }
        assert report.compatibility == COMPATIBILITY


def test_streak_counts_first_try_completions() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", ended_at=at(1), commands_total=1, commands_success=1)
        make_attempt(db, user.id, "m02-explorador", ended_at=at(2), commands_total=1, commands_success=1)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m03-navegacion")
        assert report.features["current_streak"] == 2


def test_nothing_after_before_changes_the_report() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", ended_at=at(1), commands_total=2, commands_success=2)
        before = compute_features(db, user.id, before=at(5), next_mission_id="m02-explorador")
        make_attempt(db, user.id, "m02-explorador", ended_at=at(6), commands_total=9, commands_success=1,
                     started_at=at(5, 30))
        after = compute_features(db, user.id, before=at(5), next_mission_id="m02-explorador")
        assert after.features == before.features
        assert after.ready == before.ready


def test_abandoned_attempts_count_in_average_attempts() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", status="abandoned", attempt_number=1,
                     ended_at=at(1))
        make_attempt(db, user.id, "m01-primera-terminal", status="expired", attempt_number=2,
                     ended_at=at(2))
        make_attempt(db, user.id, "m01-primera-terminal", attempt_number=3, ended_at=at(3),
                     commands_total=1, commands_success=1)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m02-explorador")
        assert report.features["average_attempts"] == 3.0
        assert report.features["current_streak"] == 0


def test_only_first_completion_counts_for_metrics() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", attempt_number=1, ended_at=at(1),
                     commands_total=2, commands_success=2)
        make_attempt(db, user.id, "m01-primera-terminal", attempt_number=2, is_replay=True,
                     ended_at=at(2), commands_total=10, commands_success=0)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m02-explorador")
        assert report.features["missions_completed"] == 1
        assert report.features["accuracy"] == 1.0
        assert report.features["average_attempts"] == 1.0


def test_report_is_json_serializable() -> None:
    with open_db() as db:
        user = make_user(db)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m01-primera-terminal")
        payload = json.loads(json.dumps(report.to_dict()))
        assert payload["ready"] is False
        assert set(payload) == {
            "ready", "reason", "model_version", "features", "compatibility",
            "computed_at", "history_window_end",
        }


def test_feature_list_matches_real_adaptive_metadata() -> None:
    metadata = json.loads((REAL_MODELS_DIR / "adaptive_metadata.json").read_text(encoding="utf-8"))
    assert list(FEATURE_NAMES) == metadata["features"]
    assert "ranking_percentile" not in FEATURE_NAMES
    assert "ranking_percentile" not in metadata["features"]
    assert read_model_version(REAL_MODELS_DIR) == metadata["version"] == "2.0.0"


def test_ranking_percentile_is_not_reported() -> None:
    with open_db() as db:
        user = make_user(db)
        report = compute_features(db, user.id, before=at(10), next_mission_id="m01-primera-terminal")
        assert "ranking_percentile" not in report.features
        assert set(report.features) == set(FEATURE_NAMES)


def test_model_version_is_none_when_metadata_missing(tmp_path) -> None:  # type: ignore[no-untyped-def]
    assert read_model_version(tmp_path) is None
    assert adaptive_features.read_model_version(tmp_path / "no-existe") is None
