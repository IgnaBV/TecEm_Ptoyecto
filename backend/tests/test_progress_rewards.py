"""Recompensas de XP (docs/CONTRACT_PHASE6.md §2.4 y §5)."""

from __future__ import annotations

import threading

from sqlalchemy import func, select

from app.database import session as db_session
from app.models.progress import XpTransaction
from app.services.lab.limits import utc_now
from app.services.progress import rewards
from tests.progress_support import at, make_attempt, make_user, open_db


def _rows(user_id: int, mission_id: str) -> int:
    with db_session.SessionLocal() as db:
        return db.scalar(
            select(func.count())
            .select_from(XpTransaction)
            .where(XpTransaction.user_id == user_id, XpTransaction.mission_id == mission_id)
        ) or 0


def test_first_completion_grants_mission_xp_once() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, "m01-primera-terminal", commands_total=2, commands_success=2)
        result = rewards.grant_mission_completion(db, attempt, at(1))
        db.commit()
        assert result == rewards.RewardResult(
            xp_awarded=100, reward_status="granted", base_xp=100, bonus_xp=0
        )
        assert rewards.xp_total(db, user.id) == 100
        assert rewards.xp_for_attempt(db, attempt.id) == 100


def test_second_call_for_same_mission_is_already_rewarded() -> None:
    with open_db() as db:
        user = make_user(db)
        first = make_attempt(db, user.id, "m02-explorador", attempt_number=1)
        rewards.grant_mission_completion(db, first, at(1))
        db.commit()
        again = make_attempt(db, user.id, "m02-explorador", attempt_number=2)
        result = rewards.grant_mission_completion(db, again, at(2))
        db.commit()
        assert result.reward_status == "already_rewarded"
        assert result.xp_awarded == 0
        assert result.base_xp == 100
        assert rewards.xp_total(db, user.id) == 100
        assert rewards.xp_for_attempt(db, again.id) == 0


def test_replay_gets_no_xp() -> None:
    with open_db() as db:
        user = make_user(db)
        original = make_attempt(db, user.id, "m05-construye", attempt_number=1)
        rewards.grant_mission_completion(db, original, at(1))
        db.commit()
        replay = make_attempt(db, user.id, "m05-construye", attempt_number=2, is_replay=True)
        result = rewards.grant_mission_completion(db, replay, at(3))
        db.commit()
        assert result.reward_status == "already_rewarded"
        assert _rows(user.id, "m05-construye") == 1


def test_amount_comes_from_mission_row() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, "m12-desafio-final")
        result = rewards.grant_mission_completion(db, attempt, at(1))
        db.commit()
        assert result.xp_awarded == 250
        assert rewards.xp_total(db, user.id) == 250


def test_session_stays_usable_after_already_rewarded() -> None:
    with open_db() as db:
        user = make_user(db)
        rewards.grant_mission_completion(db, make_attempt(db, user.id, "m03-navegacion"), at(1))
        db.commit()
        second = make_attempt(db, user.id, "m03-navegacion", attempt_number=2)
        rewards.grant_mission_completion(db, second, at(2))
        # El savepoint fallido no debe romper la transaccion externa.
        db.commit()
        assert rewards.xp_total(db, user.id) == 100


def test_two_threads_reward_only_once() -> None:
    setup = open_db()
    user = make_user(setup)
    first = make_attempt(setup, user.id, "m04-lectura", attempt_number=1)
    second = make_attempt(setup, user.id, "m04-lectura", attempt_number=2)
    setup.commit()
    first_id, second_id = first.id, second.id
    setup.close()

    barrier = threading.Barrier(2)
    results: list[str] = []
    errors: list[BaseException] = []

    def worker(attempt_id: str, when: int) -> None:
        try:
            with db_session.SessionLocal() as db:
                attempt = db.get(type(first), attempt_id)
                assert attempt is not None
                barrier.wait()
                outcome = rewards.grant_mission_completion(db, attempt, at(when))
                db.commit()
                results.append(outcome.reward_status)
        except BaseException as exc:  # noqa: BLE001 - se re-lanza en el hilo principal
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(first_id, 1)),
        threading.Thread(target=worker, args=(second_id, 2)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not errors, errors
    assert sorted(results) == ["already_rewarded", "granted"]
    assert _rows(user.id, "m04-lectura") == 1


def test_xp_total_is_zero_without_rewards() -> None:
    with open_db() as db:
        user = make_user(db)
        assert rewards.xp_total(db, user.id) == 0
        assert rewards.xp_for_attempt(db, "no-existe") == 0


def test_xp_is_summed_across_missions() -> None:
    with open_db() as db:
        user = make_user(db)
        for mission_id in ("m01-primera-terminal", "m05-construye", "m09-limpieza"):
            rewards.grant_mission_completion(db, make_attempt(db, user.id, mission_id), utc_now())
        db.commit()
        assert rewards.xp_total(db, user.id) == 100 + 150 + 250
