"""Logros (docs/CONTRACT_PHASE6.md §7)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select

from app.database import session as db_session
from app.models.progress import Achievement, UserAchievement
from app.services.missions.catalog import MISSIONS
from app.services.progress import achievements
from app.services.progress.achievements_catalog import ACHIEVEMENTS
from tests.progress_support import at, make_attempt, make_user, open_db


def _ids(specs: list) -> list[str]:  # type: ignore[type-arg]
    return [spec.id for spec in specs]


def _complete(db, user_id: int, mission_id: str, *, when, commands: int = 2, failed: int = 0):  # type: ignore[no-untyped-def]
    attempt = make_attempt(
        db,
        user_id,
        mission_id,
        ended_at=when,
        commands_total=commands,
        commands_success=commands - failed,
    )
    return attempt


def test_primer_paso_then_no_duplicates() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = _complete(db, user.id, "m01-primera-terminal", when=at(1))
        first = achievements.evaluate_on_completion(db, attempt, at(1))
        assert "primer-paso" in _ids(first)
        db.commit()
        again = achievements.evaluate_on_completion(db, attempt, at(1))
        db.commit()
        assert again == []
        count = db.scalar(
            select(func.count())
            .select_from(UserAchievement)
            .where(UserAchievement.user_id == user.id, UserAchievement.achievement_id == "primer-paso")
        )
        assert count == 1


def test_sin_errores_requires_commands_and_no_failures() -> None:
    with open_db() as db:
        user = make_user(db)
        clean = _complete(db, user.id, "m01-primera-terminal", when=at(1), commands=3)
        assert "sin-errores" in _ids(achievements.evaluate_on_completion(db, clean, at(1)))
        db.commit()

        other = make_user(db)
        with_error = _complete(db, other.id, "m01-primera-terminal", when=at(1), commands=3, failed=1)
        assert "sin-errores" not in _ids(achievements.evaluate_on_completion(db, with_error, at(1)))
        db.commit()

        empty = make_user(db)
        no_commands = _complete(db, empty.id, "m01-primera-terminal", when=at(1), commands=0)
        assert "sin-errores" not in _ids(achievements.evaluate_on_completion(db, no_commands, at(1)))


def test_explorador_when_chapter_one_is_done() -> None:
    with open_db() as db:
        user = make_user(db)
        for position, mission_id in enumerate(("m01-primera-terminal", "m02-explorador", "m03-navegacion")):
            _complete(db, user.id, mission_id, when=at(position + 1))
        last = _complete(db, user.id, "m04-lectura", when=at(5))
        unlocked = _ids(achievements.evaluate_on_completion(db, last, at(5)))
        assert "explorador" in unlocked
        assert "organizador" not in unlocked
        assert "maestro-terminal" not in unlocked


def test_organizador_when_chapter_two_is_done() -> None:
    with open_db() as db:
        user = make_user(db)
        for position, mission_id in enumerate(("m05-construye", "m06-primeros-archivos", "m07-copias")):
            _complete(db, user.id, mission_id, when=at(position + 1))
        last = _complete(db, user.id, "m08-organizacion", when=at(5))
        assert "organizador" in _ids(achievements.evaluate_on_completion(db, last, at(5)))


def test_constancia_needs_three_distinct_utc_days() -> None:
    with open_db() as db:
        user = make_user(db)
        day = timedelta(days=1)
        _complete(db, user.id, "m01-primera-terminal", when=at(0))
        _complete(db, user.id, "m02-explorador", when=at(0, 30) + day)
        same_day = _complete(db, user.id, "m03-navegacion", when=at(1) + day)
        assert "constancia" not in _ids(achievements.evaluate_on_completion(db, same_day, at(1) + day))
        db.commit()

        third = _complete(db, user.id, "m04-lectura", when=at(2) + 2 * day)
        assert "constancia" in _ids(achievements.evaluate_on_completion(db, third, at(2) + 2 * day))


def test_constancia_ignores_repeated_days() -> None:
    with open_db() as db:
        user = make_user(db)
        _complete(db, user.id, "m01-primera-terminal", when=at(1))
        _complete(db, user.id, "m02-explorador", when=at(2))
        third = _complete(db, user.id, "m03-navegacion", when=at(3))
        assert "constancia" not in _ids(achievements.evaluate_on_completion(db, third, at(3)))


def test_maestro_terminal_when_every_mission_is_done() -> None:
    with open_db() as db:
        user = make_user(db)
        missions = [mission.id for mission in MISSIONS]
        for position, mission_id in enumerate(missions[:-1]):
            _complete(db, user.id, mission_id, when=at(position + 1))
        last = _complete(db, user.id, missions[-1], when=at(20))
        unlocked = _ids(achievements.evaluate_on_completion(db, last, at(20)))
        assert "maestro-terminal" in unlocked
        assert "explorador" in unlocked
        assert "organizador" in unlocked


def test_unavailable_achievement_is_not_granted() -> None:
    with open_db() as db:
        row = db.get(Achievement, "sin-errores")
        assert row is not None
        row.available = False
        db.commit()
        try:
            user = make_user(db)
            attempt = _complete(db, user.id, "m01-primera-terminal", when=at(1), commands=2)
            assert "sin-errores" not in _ids(achievements.evaluate_on_completion(db, attempt, at(1)))
        finally:
            row.available = True
            db.commit()


def test_achievements_for_attempt_lists_that_attempt_only() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = _complete(db, user.id, "m01-primera-terminal", when=at(1), commands=2)
        earned = _ids(achievements.evaluate_on_completion(db, attempt, at(1)))
        db.commit()
        listed = _ids(achievements.achievements_for_attempt(db, attempt.id))
        assert listed == earned
        assert achievements.achievements_for_attempt(db, "no-existe") == []


def test_list_for_user_reports_catalog_state() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = _complete(db, user.id, "m01-primera-terminal", when=at(1), commands=2)
        achievements.evaluate_on_completion(db, attempt, at(1))
        db.commit()
        items = achievements.list_for_user(db, user.id)
        assert [item.id for item in items] == [spec.id for spec in sorted(ACHIEVEMENTS, key=lambda s: s.position)]
        by_id = {item.id: item for item in items}
        assert by_id["primer-paso"].earned is True
        assert by_id["primer-paso"].earned_at is not None
        assert by_id["maestro-terminal"].earned is False
        assert by_id["maestro-terminal"].earned_at is None


def test_catalog_has_six_achievements_in_db() -> None:
    with db_session.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Achievement)) == len(ACHIEVEMENTS) == 6
