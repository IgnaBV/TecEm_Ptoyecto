"""Rendimiento por intento y resumen (docs/CONTRACT_PHASE6.md §8.1 y §10.2)."""

from __future__ import annotations

from datetime import timedelta

from app.models.mission import MissionAttempt
from app.services.progress import performance
from tests.progress_support import add_help, at, make_attempt, make_user, open_db


def test_no_history_gives_empty_summary_without_division() -> None:
    with open_db() as db:
        user = make_user(db)
        summary = performance.summary(db, user.id)
        assert summary.attempts_total == 0
        assert summary.attempts_completed == 0
        assert summary.commands_total == 0
        assert summary.command_success_rate is None
        assert summary.average_completion_seconds is None
        assert summary.help_requests == 0
        assert summary.hints_used == 0


def test_rate_is_none_without_commands_and_exact_otherwise() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", commands_total=0)
        assert performance.summary(db, user.id).command_success_rate is None
        make_attempt(db, user.id, "m02-explorador", attempt_number=1, commands_total=4, commands_success=3)
        assert performance.summary(db, user.id).command_success_rate == 0.75


def test_elapsed_for_completed_uses_ended_at() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(
            db, user.id, "m01-primera-terminal", started_at=at(0), ended_at=at(0, 30)
        )
        assert performance.elapsed_seconds(attempt) == 1800.0


def test_elapsed_for_active_uses_last_activity() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(
            db,
            user.id,
            "m01-primera-terminal",
            status="active",
            started_at=at(0),
            last_activity_at=at(0, 10),
        )
        assert performance.elapsed_seconds(attempt) == 600.0


def test_elapsed_is_never_negative() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(
            db,
            user.id,
            "m01-primera-terminal",
            status="active",
            started_at=at(1),
            last_activity_at=at(0),
        )
        assert performance.elapsed_seconds(attempt) == 0.0


def test_average_completion_only_counts_completed() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, "m01-primera-terminal", started_at=at(0), ended_at=at(0, 10))
        make_attempt(db, user.id, "m02-explorador", started_at=at(1), ended_at=at(1, 30))
        make_attempt(
            db,
            user.id,
            "m03-navegacion",
            status="abandoned",
            started_at=at(2),
            ended_at=at(2, 50),
            attempt_number=1,
        )
        summary = performance.summary(db, user.id)
        assert summary.attempts_completed == 2
        assert summary.attempts_abandoned == 1
        assert summary.average_completion_seconds == 1200.0


def test_attempts_replays_and_help_are_counted_apart() -> None:
    with open_db() as db:
        user = make_user(db)
        first = make_attempt(db, user.id, "m01-primera-terminal", attempt_number=1)
        make_attempt(db, user.id, "m01-primera-terminal", attempt_number=2, is_replay=True)
        make_attempt(
            db, user.id, "m02-explorador", status="expired", attempt_number=1
        )
        add_help(db, first.id, "hint", hint_level=1)
        add_help(db, first.id, "hint", hint_level=2)
        add_help(db, first.id, "tutor_message")
        add_help(db, first.id, "tutor_topic")
        summary = performance.summary(db, user.id)
        assert summary.attempts_total == 3
        assert summary.attempts_expired == 1
        assert summary.replays == 1
        assert summary.help_requests == 2
        assert summary.hints_used == 2


def test_attempt_metrics_split_hints_from_requests() -> None:
    attempt = MissionAttempt(
        id="11111111-1111-1111-1111-111111111111",
        user_id=1,
        mission_id="m01-primera-terminal",
        status="active",
        attempt_number=1,
        is_replay=False,
        started_at=at(0),
        last_activity_at=at(0, 5),
        ended_at=None,
        restarts=2,
        validation_requests=1,
        commands_total=3,
        commands_success=2,
        commands_failed=1,
        syntax_errors=1,
        invalid_operations=0,
        objectives_total=2,
        objectives_completed=1,
    )
    metrics = performance.attempt_metrics(attempt, {"hint": 1, "tutor_message": 2, "tutor_explain_error": 1})
    assert metrics.help_requests == 3
    assert metrics.hints_used == 1
    assert metrics.elapsed_seconds == 300.0
    assert metrics.restarts == 2
    assert metrics.ended_at is None


def test_attempt_metrics_without_events_are_zero() -> None:
    attempt = MissionAttempt(
        id="22222222-2222-2222-2222-222222222222",
        user_id=1,
        mission_id="m01-primera-terminal",
        status="completed",
        attempt_number=1,
        is_replay=False,
        started_at=at(0),
        last_activity_at=at(0, 5),
        ended_at=at(0, 5) + timedelta(seconds=7),
        objectives_total=2,
    )
    metrics = performance.attempt_metrics(attempt, {})
    assert metrics.help_requests == 0
    assert metrics.hints_used == 0
    assert metrics.elapsed_seconds == 307.0
