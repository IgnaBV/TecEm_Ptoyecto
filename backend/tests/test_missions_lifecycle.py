"""Ciclo de vida de los intentos (docs/CONTRACT_PHASE6.md §4), a nivel de servicio y sin HTTP.

Las pruebas usan usuarios nuevos y sesiones propias de SQLAlchemy. Los instantes se ajustan
directamente en la base cuando hace falta (inactividad, dias distintos de completado).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.database import session as db_session
from app.database.init_db import init_db
from app.models.lab import LabNode, LabSession
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.models.progress import UserAchievement, XpTransaction
from app.services.lab import session_service
from app.services.lab.limits import LabLimits, utc_now
from app.services.lab.vfs import VirtualFileSystem
from app.services.missions import lifecycle
from app.services.missions.lifecycle import (
    ActiveAttemptExistsError,
    AttemptNotActiveError,
    MissionLockedError,
    MissionRateLimitedError,
)
from app.services.missions.rate_limit import get_start_rate_limiter
from app.services.progress import rewards
from tests.missions_support import SOLUTIONS
from tests.progress_support import make_user


@dataclass
class Ctx:
    db: Any
    user_id: int
    settings: Settings


@pytest.fixture
def ctx() -> Iterator[Ctx]:
    init_db()
    db = db_session.SessionLocal()
    user = make_user(db)
    db.commit()
    get_start_rate_limiter().reset()
    yield Ctx(db=db, user_id=user.id, settings=get_settings())
    db.close()
    get_start_rate_limiter().reset()


def _play(ctx: Ctx, attempt_id: str, mission_id: str) -> None:
    for command in SOLUTIONS[mission_id]:
        lifecycle.execute(ctx.db, ctx.user_id, attempt_id, command, ctx.settings)


def _complete(ctx: Ctx, mission_id: str) -> lifecycle.ValidateOutcome:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, mission_id, ctx.settings)
    _play(ctx, attempt.id, mission_id)
    outcome = lifecycle.validate(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert outcome.completed, [item for item in outcome.objectives if not item.completed]
    return outcome


def _xp_rows(ctx: Ctx, mission_id: str) -> list[XpTransaction]:
    ctx.db.expire_all()
    return list(
        ctx.db.scalars(
            select(XpTransaction).where(
                XpTransaction.user_id == ctx.user_id, XpTransaction.mission_id == mission_id
            )
        ).all()
    )


def _xp_total(ctx: Ctx) -> int:
    return rewards.xp_total(ctx.db, ctx.user_id)


# ---------------------------------------------------------------------------
# start
# ---------------------------------------------------------------------------
def test_start_creates_an_active_attempt_with_mission_environment(ctx: Ctx) -> None:
    attempt, created = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert created is True
    assert attempt.status == "active"
    assert attempt.attempt_number == 1
    assert attempt.is_replay is False
    assert attempt.objectives_total == 2
    assert attempt.features_snapshot is not None
    assert attempt.features_snapshot["ready"] is False  # sin historial previo

    env = ctx.db.get(LabSession, attempt.lab_session_id)
    assert env is not None
    assert env.kind == "mission"
    assert env.user_id == ctx.user_id
    assert env.archived_at is None


def test_start_is_idempotent_for_the_same_mission(ctx: Ctx) -> None:
    first, created_first = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    again, created_again = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert created_first is True
    assert created_again is False
    assert again.id == first.id


def test_start_with_another_active_mission_is_a_conflict(ctx: Ctx) -> None:
    # Solo se puede empezar una mision con prerrequisitos cumplidos: para tener otra activa
    # y pedir una distinta (409, no 403) hay que usar una repeticion de una mision completada.
    _complete(ctx, "m01-primera-terminal")
    lifecycle.start(ctx.db, ctx.user_id, "m02-explorador", ctx.settings)
    with pytest.raises(ActiveAttemptExistsError) as raised:
        lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert raised.value.extra["mission_id"] == "m02-explorador"
    assert raised.value.extra["active_attempt_id"]


def test_locked_mission_names_the_prerequisite(ctx: Ctx) -> None:
    with pytest.raises(MissionLockedError) as raised:
        lifecycle.start(ctx.db, ctx.user_id, "m02-explorador", ctx.settings)
    assert "Tu primera terminal" in raised.value.message


def test_start_rate_limit_counts_only_new_attempts(ctx: Ctx) -> None:
    settings = ctx.settings.model_copy(update={"MISSION_START_RATE_LIMIT_PER_HOUR": 2})
    lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", settings)
    lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", settings)  # reanudar no cuenta
    attempt = lifecycle.get_active(ctx.db, ctx.user_id, settings)
    assert attempt is not None
    lifecycle.abandon(ctx.db, ctx.user_id, attempt.id, settings)
    lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", settings)  # segunda creacion
    active = lifecycle.get_active(ctx.db, ctx.user_id, settings)
    assert active is not None
    lifecycle.abandon(ctx.db, ctx.user_id, active.id, settings)
    with pytest.raises(MissionRateLimitedError):
        lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", settings)


# ---------------------------------------------------------------------------
# execute y contadores
# ---------------------------------------------------------------------------
def test_execute_updates_counters_and_does_not_complete(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "pwd", ctx.settings)
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "orden-rara", ctx.settings)  # 127
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "cd noexiste", ctx.settings)  # fallo
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "", ctx.settings)  # vacio: no cuenta
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "ls -l", ctx.settings)  # no soportado

    row = ctx.db.get(MissionAttempt, attempt.id, populate_existing=True)
    assert row is not None
    assert row.status == "active"
    assert row.commands_total == 4
    assert row.commands_success == 1
    assert row.commands_failed == 3
    assert row.syntax_errors == 2  # unknown_command y unsupported
    assert row.objectives_completed == 1  # solo pwd


def test_execute_on_a_finished_attempt_is_409(ctx: Ctx) -> None:
    attempt = _complete(ctx, "m01-primera-terminal").attempt
    with pytest.raises(AttemptNotActiveError):
        lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "pwd", ctx.settings)


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------
def test_validate_without_objectives_counts_a_request_and_keeps_the_attempt(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "pwd", ctx.settings)
    outcome = lifecycle.validate(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert outcome.completed is False
    assert outcome.summary is None
    row = ctx.db.get(MissionAttempt, attempt.id, populate_existing=True)
    assert row is not None
    assert row.status == "active"
    assert row.validation_requests == 1


def test_validate_completes_once_and_second_call_is_already_completed(ctx: Ctx) -> None:
    first = _complete(ctx, "m01-primera-terminal")
    assert first.summary is not None
    assert first.summary.xp_awarded == 100
    assert first.summary.reward_status == "granted"

    second = lifecycle.validate(ctx.db, ctx.user_id, first.attempt.id, ctx.settings)
    assert second.completed is True
    assert second.already_completed is True
    assert second.summary is not None
    assert second.summary.xp_awarded == 100  # el del libro para ese intento
    assert len(_xp_rows(ctx, "m01-primera-terminal")) == 1
    assert _xp_total(ctx) == 100


def test_completing_archives_the_environment_and_keeps_the_personal_lab(ctx: Ctx) -> None:
    limits = LabLimits.from_settings(ctx.settings)
    personal = session_service.create_personal_session(ctx.db, limits, ctx.user_id)
    personal_id = personal.id
    vfs = VirtualFileSystem.load(ctx.db, personal_id, limits)
    vfs.create_file(vfs.home, "sentinela.txt", "personal\n")
    ctx.db.commit()
    before = _names_in(ctx, personal_id)

    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    env_id = attempt.lab_session_id
    _play(ctx, attempt.id, "m01-primera-terminal")
    lifecycle.validate(ctx.db, ctx.user_id, attempt.id, ctx.settings)

    env = ctx.db.get(LabSession, env_id, populate_existing=True)
    assert env is not None and env.archived_at is not None
    personal_row = ctx.db.get(LabSession, personal_id, populate_existing=True)
    assert personal_row is not None and personal_row.archived_at is None
    assert _names_in(ctx, personal_id) == before


def test_replay_gives_no_xp_but_is_marked_as_replay(ctx: Ctx) -> None:
    _complete(ctx, "m01-primera-terminal")
    attempt, created = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert created is True
    assert attempt.attempt_number == 2
    assert attempt.is_replay is True
    _play(ctx, attempt.id, "m01-primera-terminal")
    outcome = lifecycle.validate(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert outcome.completed is True
    assert outcome.summary is not None
    assert outcome.summary.xp_awarded == 0
    assert outcome.summary.reward_status == "already_rewarded"
    assert _xp_total(ctx) == 100
    assert len(_xp_rows(ctx, "m01-primera-terminal")) == 1


def test_level_up_is_reported_when_the_threshold_is_crossed(ctx: Ctx) -> None:
    first = _complete(ctx, "m01-primera-terminal")
    assert first.summary is not None
    assert first.summary.level.level == 1
    assert first.summary.level_up is False
    second = _complete(ctx, "m02-explorador")
    assert second.summary is not None
    # 200 XP alcanzan el nivel 2: aqui es donde se produce la subida.
    assert second.summary.xp_total == 200
    assert second.summary.level.level == 2
    assert second.summary.level_up is True
    assert second.summary.previous_level == 1
    third = _complete(ctx, "m03-navegacion")
    assert third.summary is not None
    assert third.summary.xp_total == 300
    assert third.summary.level_up is False
    assert third.summary.previous_level == 2
    assert third.summary.next_mission_id == "m04-lectura"


def test_concurrent_validations_award_xp_once(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    _play(ctx, attempt.id, "m01-primera-terminal")
    ctx.db.commit()
    attempt_id = attempt.id
    user_id = ctx.user_id
    settings = ctx.settings
    barrier = threading.Barrier(2)
    outcomes: list[lifecycle.ValidateOutcome] = []
    errors: list[BaseException] = []

    def worker() -> None:
        session = db_session.SessionLocal()
        try:
            barrier.wait()
            outcomes.append(lifecycle.validate(session, user_id, attempt_id, settings))
        except BaseException as exc:  # noqa: BLE001 - se reporta en el hilo principal
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert not errors, errors
    assert len(outcomes) == 2
    assert all(outcome.completed for outcome in outcomes)
    assert sum(1 for outcome in outcomes if outcome.already_completed) == 1
    rows = _xp_rows(ctx, "m01-primera-terminal")
    assert len(rows) == 1
    assert rows[0].amount == 100


# ---------------------------------------------------------------------------
# hint, restart, abandon y expiracion
# ---------------------------------------------------------------------------
def test_hints_are_revealed_once_per_level_and_capped_at_three(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    first = lifecycle.hint(ctx.db, ctx.user_id, attempt.id, ctx.settings, accept_assistance=True)
    assert [level for level, _ in first.revealed] == [1]
    lifecycle.hint(ctx.db, ctx.user_id, attempt.id, ctx.settings, accept_assistance=True)
    third = lifecycle.hint(ctx.db, ctx.user_id, attempt.id, ctx.settings, accept_assistance=True)
    assert [level for level, _ in third.revealed] == [1, 2, 3]
    assert third.total == 3
    again = lifecycle.hint(ctx.db, ctx.user_id, attempt.id, ctx.settings, accept_assistance=True)
    assert [level for level, _ in again.revealed] == [1, 2, 3]
    count = ctx.db.scalar(
        select(func.count())
        .select_from(MissionHelpEvent)
        .where(MissionHelpEvent.attempt_id == attempt.id, MissionHelpEvent.kind == "hint")
    )
    assert count == 3


def test_restart_rebuilds_the_filesystem_and_keeps_counters(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "mkdir fotos", ctx.settings)
    env_id = attempt.lab_session_id
    shell_snapshot = _names_in(ctx, env_id)
    assert "fotos" in shell_snapshot

    restarted = lifecycle.restart(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert restarted.restarts == 1
    assert restarted.commands_total == 1  # los contadores se conservan
    assert "fotos" not in _names_in(ctx, env_id)


def test_abandon_gives_no_xp_and_is_idempotent(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    env_id = attempt.lab_session_id
    abandoned = lifecycle.abandon(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert abandoned.status == "abandoned"
    again = lifecycle.abandon(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert again.status == "abandoned"
    assert _xp_total(ctx) == 0
    env = ctx.db.get(LabSession, env_id, populate_existing=True)
    assert env is not None and env.archived_at is not None
    assert lifecycle.get_active(ctx.db, ctx.user_id, ctx.settings) is None


def test_an_inactive_attempt_expires_after_the_ttl(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    env_id = attempt.lab_session_id
    row = ctx.db.get(MissionAttempt, attempt.id, populate_existing=True)
    assert row is not None
    row.last_activity_at = utc_now() - timedelta(hours=ctx.settings.MISSION_ATTEMPT_TTL_HOURS + 1)
    ctx.db.commit()

    assert lifecycle.get_active(ctx.db, ctx.user_id, ctx.settings) is None
    expired = lifecycle.get_attempt(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    assert expired.status == "expired"
    env = ctx.db.get(LabSession, env_id, populate_existing=True)
    assert env is not None and env.archived_at is not None
    with pytest.raises(AttemptNotActiveError):
        lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "pwd", ctx.settings)


def test_starting_another_mission_expires_a_stale_attempt(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    row = ctx.db.get(MissionAttempt, attempt.id, populate_existing=True)
    assert row is not None
    row.last_activity_at = utc_now() - timedelta(hours=ctx.settings.MISSION_ATTEMPT_TTL_HOURS + 1)
    ctx.db.commit()
    replacement, created = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert created is True
    assert replacement.id != attempt.id
    old = ctx.db.get(MissionAttempt, attempt.id, populate_existing=True)
    assert old is not None and old.status == "expired"


def test_progress_survives_a_new_session(ctx: Ctx) -> None:
    _complete(ctx, "m01-primera-terminal")
    fresh = db_session.SessionLocal()
    try:
        assert rewards.xp_total(fresh, ctx.user_id) == 100
        achievements = fresh.scalars(
            select(UserAchievement).where(UserAchievement.user_id == ctx.user_id)
        ).all()
        assert {item.achievement_id for item in achievements} >= {"primer-paso", "sin-errores"}
    finally:
        fresh.close()


def _names_in(ctx: Ctx, env_id: str) -> set[str]:
    ctx.db.expire_all()
    return set(
        ctx.db.scalars(select(LabNode.name).where(LabNode.session_id == env_id)).all()
    )


def test_each_attempt_gets_a_fresh_environment(ctx: Ctx) -> None:
    attempt, _ = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    lifecycle.execute(ctx.db, ctx.user_id, attempt.id, "mkdir fotos", ctx.settings)
    lifecycle.abandon(ctx.db, ctx.user_id, attempt.id, ctx.settings)
    second, created = lifecycle.start(ctx.db, ctx.user_id, "m01-primera-terminal", ctx.settings)
    assert created is True
    assert second.attempt_number == 2
    assert "fotos" not in _names_in(ctx, second.lab_session_id)
