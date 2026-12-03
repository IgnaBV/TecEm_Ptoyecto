"""Autonomia por mision, presupuesto de errores y progresion de ayuda (docs/CONTRACT_PHASE6_1.md §2, §3, §5 y §6).

Predictor SIMULADO: el modelo real se prueba en test_phase7_ranking_adaptive.py.
Las pruebas usan usuarios nuevos; las de HTTP usan el registro de IA del propio test.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.main import create_app
from app.models.adaptive import AdaptiveReward
from app.models.mission import MissionAttempt, MissionHelpEvent
from app.services.ai.registry import get_ai_registry
from app.services.auth.rate_limit import reset_rate_limits
from app.services.progress import adaptive_bonus, autonomy, help_events, performance
from tests.ai_fakes import FakeAdaptivePredictor, make_registry
from tests.missions_support import API, MISSIONS_API, csrf, execute, register, solve, start, validate
from tests.progress_support import at, make_attempt, make_user, open_db

M01 = "m01-primera-terminal"
CONFIRMATION_MESSAGE = (
    "Esta pista te orientará directamente sobre la misión. Si decides recibirla, dejarás de "
    "ser elegible para la bonificación por autonomía del 5 %. Tu XP base y las demás "
    "bonificaciones no se verán afectadas."
)


@pytest.fixture(autouse=True)
def _fresh_rate_limits() -> Iterator[None]:
    reset_rate_limits()
    yield
    reset_rate_limits()


class _Predictor:
    version = "test"

    def predict(self, features: dict[str, float]) -> dict[str, float]:
        return {"predicted_attempts": 1.0}


@contextmanager
def _client(adaptive: Any | None = None) -> Iterator[TestClient]:
    """Cliente con el registro de IA indicado (``adaptive=None``: modelo no cargado)."""
    app = create_app()
    registry = make_registry(adaptive=adaptive)
    app.dependency_overrides[get_ai_registry] = lambda: registry
    with TestClient(app) as client:
        yield client


def _event(db: Any, attempt_id: str, kind: str, *, hint_level: int | None = None,
           objective_key: str | None = None, assist_level: int | None = None) -> None:
    db.add(
        MissionHelpEvent(
            attempt_id=attempt_id, kind=kind, hint_level=hint_level,
            objective_key=objective_key, assist_level=assist_level, created_at=at(),
        )
    )
    db.flush()


def _reward_row(db: Any, attempt_id: str, user_id: int, components: dict[str, Any],
                policy_version: str = "1.1", mission_id: str = M01) -> None:
    db.add(
        AdaptiveReward(
            user_id=user_id, mission_id=mission_id, attempt_id=attempt_id, status="applied",
            base_xp=100, bonus_xp=5, predicted_attempts=1.0, ranking_position=None,
            ranking_total=None, ranking_percentile=None, components=components,
            model_version="test", policy_version=policy_version, created_at=at(),
        )
    )
    db.flush()


# ---------------------------------------------------------------------------
# Unidad: formulas
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("last_level", "catalog_hints", "expected"),
    [
        (None, 0, 1),  # objetivo nuevo, sin pistas de catalogo
        (None, 2, 2),  # objetivo nuevo: empieza en el nivel del catalogo si es mayor
        (1, 0, 2),
        (2, 0, 3),
        (3, 0, 3),  # en el nivel 3 se repite el 3
        (1, 3, 3),
        (None, 5, 3),
    ],
)
def test_next_assist_level_follows_the_contract_formula(
    last_level: int | None, catalog_hints: int, expected: int
) -> None:
    assert autonomy.next_assist_level(last_level, catalog_hints) == expected


@pytest.mark.parametrize(("objectives", "budget"), [(1, 2), (2, 2), (3, 3), (5, 5)])
def test_error_budget_is_the_larger_of_two_and_the_objectives(objectives: int, budget: int) -> None:
    assert autonomy.error_budget(objectives) == budget


def test_padding_scenario_gets_no_autonomy_bonus() -> None:
    # 3 correctas, 5 errores y 20 'pwd': el presupuesto de 2 errores no lo permite.
    facts = autonomy.AutonomyFacts(assisted=False, errors=5, error_budget=2, commands=28)
    assert facts.pct() == 0.0


def test_honest_scenario_with_one_error_gets_the_autonomy_bonus() -> None:
    facts = autonomy.AutonomyFacts(assisted=False, errors=1, error_budget=2, commands=4)
    assert facts.pct() == adaptive_bonus.PERFORMANCE_BONUS == 0.05
    assert adaptive_bonus.to_bonus_xp(100, facts.pct()) == 5


def test_autonomy_component_needs_no_assistance_and_at_least_one_command() -> None:
    assert autonomy.autonomy_component(True, 0, 2, 4) == 0.0
    assert autonomy.autonomy_component(False, 0, 2, 0) == 0.0
    assert autonomy.autonomy_component(False, 2, 2, 1) == 0.05  # el limite exacto cuenta


def test_components_store_the_autonomy_block_and_keep_base_xp_out() -> None:
    facts = autonomy.AutonomyFacts(assisted=False, errors=1, error_budget=2, commands=4)
    breakdown = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=1, snapshot=None, ranking=None,
        predictor=_Predictor(), autonomy_facts=facts,
    )
    components = breakdown.components()
    assert components["autonomy"] == {
        "assisted": False, "errors": 1, "error_budget": 2, "commands": 4, "pct": 0.05,
    }
    assert components["performance_pct"] == 0.05
    assert breakdown.base_xp == 100  # la XP base no depende de la autonomia


def test_preview_never_includes_the_autonomy_component() -> None:
    breakdown = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=1, snapshot=None, ranking=None,
        predictor=_Predictor(), include_autonomy=False,
        autonomy_facts=autonomy.AutonomyFacts(assisted=False, errors=0, error_budget=2, commands=3),
    )
    assert breakdown.performance_pct == 0.0


# ---------------------------------------------------------------------------
# Persistencia y elegibilidad por mision (§3.1)
# ---------------------------------------------------------------------------
def test_assistance_on_any_non_replay_attempt_removes_eligibility_for_the_mission() -> None:
    with open_db() as db:
        user = make_user(db)
        first = make_attempt(db, user.id, M01, status="abandoned", commands_total=2, commands_success=2)
        _event(db, first.id, "hint", hint_level=1)
        make_attempt(db, user.id, M01, attempt_number=2, status="active", commands_total=1, commands_success=1)
        assert autonomy.mission_assisted(db, user.id, M01) is True
        # Otra mision del mismo estudiante no se ve afectada.
        assert autonomy.mission_assisted(db, user.id, "m02-explorador") is False


def test_eligibility_survives_expiration_and_a_new_attempt() -> None:
    with open_db() as db:
        user = make_user(db)
        expired = make_attempt(db, user.id, M01, status="expired", commands_total=1, commands_success=1)
        _event(db, expired.id, "tutor_contextual", objective_key="o1", assist_level=1)
        db.commit()
        make_attempt(db, user.id, M01, attempt_number=2, status="active", commands_total=0)
        assert autonomy.mission_assisted(db, user.id, M01) is True


def test_assistance_in_a_replay_is_ignored() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, M01, status="completed", commands_total=2, commands_success=2)
        replay = make_attempt(
            db, user.id, M01, attempt_number=2, status="active", is_replay=True, commands_total=0,
        )
        _event(db, replay.id, "tutor_solution")
        assert autonomy.mission_assisted(db, user.id, M01) is False


def test_errors_sum_across_non_replay_attempts_and_replays_do_not_count() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, M01, status="abandoned", commands_total=5, commands_success=2)  # 3 errores
        make_attempt(db, user.id, M01, attempt_number=2, status="expired", commands_total=4, commands_success=2)  # 2
        make_attempt(
            db, user.id, M01, attempt_number=3, status="active", is_replay=True,
            commands_total=10, commands_success=0,
        )
        assert autonomy.mission_errors(db, user.id, M01) == 5
        assert autonomy.mission_commands(db, user.id, M01) == 9


def test_award_for_a_replay_pays_no_autonomy_and_keeps_the_base_untouched() -> None:
    with open_db() as db:
        user = make_user(db)
        replay = make_attempt(
            db, user.id, M01, status="completed", is_replay=True,
            commands_total=4, commands_success=4, objectives_total=2,
        )
        breakdown = adaptive_bonus.award(
            db, replay, ranking=None, predictor=_Predictor(), now=at(),
        )
        db.rollback()
    assert breakdown.performance_pct == 0.0
    assert breakdown.components()["autonomy"]["assisted"] is None


def test_padding_scenario_and_honest_scenario_through_award() -> None:
    with open_db() as db:
        padded_user = make_user(db)
        padded = make_attempt(
            db, padded_user.id, M01, status="completed",
            commands_total=28, commands_success=23, objectives_total=2,
        )
        padded_result = adaptive_bonus.award(db, padded, ranking=None, predictor=_Predictor(), now=at())
        honest_user = make_user(db)
        honest = make_attempt(
            db, honest_user.id, M01, status="completed",
            commands_total=4, commands_success=3, objectives_total=2,
        )
        honest_result = adaptive_bonus.award(db, honest, ranking=None, predictor=_Predictor(), now=at())
        db.rollback()
    assert padded_result.performance_pct == 0.0
    assert honest_result.performance_pct == adaptive_bonus.PERFORMANCE_BONUS


def test_conventional_accuracy_is_unchanged_by_the_autonomy_policy() -> None:
    with open_db() as db:
        user = make_user(db)
        make_attempt(db, user.id, M01, status="completed", commands_total=28, commands_success=23)
        summary = performance.summary(db, user.id)
    assert summary.command_success_rate == round(23 / 28, 4)


def test_old_adaptive_rewards_keep_their_version_and_values() -> None:
    with open_db() as db:
        user = make_user(db)
        old = make_attempt(db, user.id, M01, status="completed", commands_total=2, commands_success=2)
        _reward_row(db, old.id, user.id, {"performance_pct": 0.05, "source": "model"}, policy_version="1.0")
        before = db.scalars(select(AdaptiveReward).where(AdaptiveReward.attempt_id == old.id)).one()
        snapshot = (before.policy_version, before.bonus_xp, dict(before.components))
        # Calcular la vista de autonomia no escribe nada.
        view = autonomy.autonomy_view(db, old, policy_active=True)
        db.expire_all()
        after = db.scalars(select(AdaptiveReward).where(AdaptiveReward.attempt_id == old.id)).one()
        assert (after.policy_version, after.bonus_xp, dict(after.components)) == snapshot
    assert view.state == "earned"  # la politica 1.0 tenia el mismo componente de autonomia


# ---------------------------------------------------------------------------
# Estados de autonomia (§3.4): orden de resolucion
# ---------------------------------------------------------------------------
def test_state_replay_comes_first() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="active", is_replay=True)
        _event(db, attempt.id, "hint", hint_level=1)
        assert autonomy.autonomy_view(db, attempt, policy_active=False).state == "replay"


def test_state_earned_and_not_earned_for_completed_attempts() -> None:
    with open_db() as db:
        user = make_user(db)
        earned = make_attempt(db, user.id, M01, status="completed", commands_total=2, commands_success=2)
        _reward_row(db, earned.id, user.id, {"autonomy": {"pct": 0.05}, "performance_pct": 0.05})
        not_earned = make_attempt(db, user.id, "m02-explorador", status="completed", commands_total=2, commands_success=2)
        _reward_row(
            db, not_earned.id, user.id, {"autonomy": {"pct": 0.0}, "performance_pct": 0.0},
            mission_id="m02-explorador",
        )
        no_row = make_attempt(db, user.id, "m03-navegacion", status="completed", commands_total=2, commands_success=2)
        assert autonomy.autonomy_view(db, earned, policy_active=False).state == "earned"
        assert autonomy.autonomy_view(db, not_earned, policy_active=True).state == "not_earned"
        assert autonomy.autonomy_view(db, no_row, policy_active=True).state == "not_earned"


def test_state_unavailable_without_the_adaptive_policy_even_if_assisted() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="active", commands_total=1, commands_success=1)
        _event(db, attempt.id, "hint", hint_level=1)
        assert autonomy.autonomy_view(db, attempt, policy_active=False).state == "unavailable"


def test_state_assisted_comes_before_too_many_errors() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="active", commands_total=5, commands_success=0)
        _event(db, attempt.id, "tutor_contextual", objective_key="o1", assist_level=1)
        view = autonomy.autonomy_view(db, attempt, policy_active=True)
    assert view.errors == 5 and view.error_budget == 2
    assert view.state == "assisted" and view.eligible is False


def test_state_too_many_errors_then_available_and_in_progress() -> None:
    with open_db() as db:
        user = make_user(db)
        failing = make_attempt(db, user.id, M01, status="active", commands_total=3, commands_success=0)
        assert autonomy.autonomy_view(db, failing, policy_active=True).state == "too_many_errors"
        idle_user = make_user(db)
        idle = make_attempt(db, idle_user.id, M01, status="active", commands_total=0)
        assert autonomy.autonomy_view(db, idle, policy_active=True).state == "available"
        working_user = make_user(db)
        working = make_attempt(db, working_user.id, M01, status="active", commands_total=2, commands_success=1)
        assert autonomy.autonomy_view(db, working, policy_active=True).state == "in_progress"


# ---------------------------------------------------------------------------
# Integridad transaccional (§6)
# ---------------------------------------------------------------------------
def test_claim_assistance_records_then_reports_duplicate_and_inactive() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="active", last_activity_at=at())
        db.commit()
        attempt_id = attempt.id

        assert help_events.claim_assistance(
            db, attempt_id, "tutor_contextual", objective_key="o1", assist_level=1
        ) == "recorded"
        assert help_events.claim_assistance(
            db, attempt_id, "tutor_contextual", objective_key="o1", assist_level=1
        ) == "duplicate"
        assert help_events.claim_assistance(
            db, attempt_id, "tutor_solution"
        ) == "recorded"
        assert help_events.claim_assistance(
            db, attempt_id, "tutor_solution"
        ) == "duplicate"
        with pytest.raises(ValueError):
            help_events.claim_assistance(db, attempt_id, "tutor_explain_error")

        kinds = db.scalars(select(MissionHelpEvent.kind).where(MissionHelpEvent.attempt_id == attempt_id)).all()
        assert sorted(kinds) == ["tutor_contextual", "tutor_solution"]  # sin eventos duplicados

        db.execute(
            update(MissionAttempt)
            .where(MissionAttempt.id == attempt_id)
            .values(status="abandoned", ended_at=at())
            .execution_options(synchronize_session=False)
        )
        db.commit()
        assert help_events.claim_assistance(
            db, attempt_id, "hint", hint_level=1
        ) == "inactive"
        assert db.scalar(
            select(func.count(MissionHelpEvent.id)).where(
                MissionHelpEvent.attempt_id == attempt_id, MissionHelpEvent.kind == "hint"
            )
        ) == 0


def test_claim_on_a_completed_attempt_is_inactive_and_writes_nothing() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="completed", commands_total=1, commands_success=1)
        db.commit()
        assert help_events.claim_assistance(
            db, attempt.id, "tutor_contextual", objective_key="o1", assist_level=1
        ) == "inactive"
        assert db.scalar(
            select(func.count(MissionHelpEvent.id)).where(MissionHelpEvent.attempt_id == attempt.id)
        ) == 0


def test_contextual_levels_and_catalog_hints_are_read_per_objective() -> None:
    with open_db() as db:
        user = make_user(db)
        attempt = make_attempt(db, user.id, M01, status="active")
        db.commit()
        for level in (1, 2):
            help_events.claim_assistance(db, attempt.id, "tutor_contextual", objective_key="o1", assist_level=level)
        help_events.claim_assistance(db, attempt.id, "tutor_contextual", objective_key="o2", assist_level=1)
        help_events.claim_assistance(db, attempt.id, "hint", hint_level=1)
        assert help_events.contextual_levels(db, attempt.id) == {"o1": 2, "o2": 1}
        assert help_events.catalog_hints_revealed(db, attempt.id) == 1


# ---------------------------------------------------------------------------
# HTTP: confirmacion de pistas, persistencia y estado
# ---------------------------------------------------------------------------
def test_hint_asks_for_confirmation_then_accepts_and_records_once() -> None:
    with _client() as client:
        auth = register(client, "Confirmacion")
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        path = f"{MISSIONS_API}/attempts/{attempt_id}/hint"

        refused = client.post(path, headers=csrf(auth))
        assert refused.status_code == 409
        assert refused.json()["detail"] == {"code": "assistance_confirmation_required", "message": CONFIRMATION_MESSAGE}
        assert client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()["hints_revealed"] == []

        accepted = client.post(path, json={"accept_assistance": True}, headers=csrf(auth))
        assert accepted.status_code == 200
        assert [item["level"] for item in accepted.json()["hints_revealed"]] == [1]

        view = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()
        assert view["autonomy"]["eligible"] is False and view["autonomy"]["assisted"] is True
        # Ya no es elegible: la siguiente pista no pide confirmacion.
        again = client.post(path, headers=csrf(auth))
        assert again.status_code == 200
        assert [item["level"] for item in again.json()["hints_revealed"]] == [1, 2]


def test_hint_body_must_be_a_strict_boolean_object() -> None:
    with _client() as client:
        auth = register(client, "Cuerpo estricto")
        attempt_id = start(client, auth, M01).json()["attempt_id"]
        path = f"{MISSIONS_API}/attempts/{attempt_id}/hint"
        assert client.post(path, json={"accept_assistance": "si"}, headers=csrf(auth)).status_code == 422
        assert client.post(path, json={"extra": 1}, headers=csrf(auth)).status_code == 422


def test_eligibility_persists_after_restart_abandon_and_a_new_attempt() -> None:
    with _client() as client:
        auth = register(client, "Persistencia")
        first_id = start(client, auth, M01).json()["attempt_id"]
        client.post(f"{MISSIONS_API}/attempts/{first_id}/hint", json={"accept_assistance": True}, headers=csrf(auth))
        execute(client, auth, first_id, "cd no-existe")

        restarted = client.post(f"{MISSIONS_API}/attempts/{first_id}/restart", headers=csrf(auth)).json()
        assert restarted["autonomy"]["assisted"] is True
        assert restarted["autonomy"]["errors"] == 1  # reiniciar conserva los errores

        client.post(f"{MISSIONS_API}/attempts/{first_id}/abandon", headers=csrf(auth))
        second = start(client, auth, M01)
        assert second.status_code == 201
        view = second.json()
        assert view["attempt_number"] == 2
        assert view["autonomy"]["eligible"] is False
        assert view["autonomy"]["errors"] == 1  # el error del intento abandonado sigue contando


def test_expired_attempt_keeps_assistance_for_the_next_attempt() -> None:
    with _client() as client:
        auth = register(client, "Expirada")
        user_id = auth["user"]["id"]
        with open_db() as db:
            expired = make_attempt(db, user_id, M01, status="expired", commands_total=0)
            _event(db, expired.id, "tutor_solution")
            db.commit()
        view = start(client, auth, M01).json()
        assert view["attempt_number"] == 2
        assert view["autonomy"]["assisted"] is True and view["autonomy"]["eligible"] is False


def test_replay_hints_never_ask_for_confirmation() -> None:
    with _client(adaptive=FakeAdaptivePredictor()) as client:
        auth = register(client, "Repeticion")
        solve(client, auth, M01)
        replay_id = start(client, auth, M01).json()["attempt_id"]
        response = client.post(f"{MISSIONS_API}/attempts/{replay_id}/hint", headers=csrf(auth))
        assert response.status_code == 200
        assert client.get(f"{MISSIONS_API}/attempts/{replay_id}").json()["autonomy"]["state"] == "replay"


def test_active_attempt_states_over_http_with_the_policy_loaded() -> None:
    with _client(adaptive=FakeAdaptivePredictor()) as client:
        auth = register(client, "Estados")
        attempt = start(client, auth, M01).json()
        attempt_id = attempt["attempt_id"]
        assert attempt["autonomy"]["state"] == "available"
        assert attempt["autonomy"]["policy_active"] is True
        assert attempt["autonomy"]["bonus_pct"] == 0.05

        execute(client, auth, attempt_id, "pwd")
        view = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()
        assert view["autonomy"]["state"] == "in_progress"

        budget = view["autonomy"]["error_budget"]
        for _ in range(budget + 1):
            execute(client, auth, attempt_id, "cd no-existe")
        view = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()
        assert view["autonomy"]["state"] == "too_many_errors"

        client.post(f"{MISSIONS_API}/attempts/{attempt_id}/hint", json={"accept_assistance": True}, headers=csrf(auth))
        view = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()
        assert view["autonomy"]["state"] == "assisted"


def test_completed_attempt_reports_earned_or_not_earned_over_http() -> None:
    with _client(adaptive=FakeAdaptivePredictor()) as client:
        auth = register(client, "Ganada")
        summary = solve(client, auth, M01)["summary"]
        assert summary["adaptive_bonus"]["performance_pct"] == pytest.approx(0.05)
        attempt_id = client.get(f"{API}/progress/me/history").json()["items"][0]["attempt_id"]
        state = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()["autonomy"]["state"]
        assert state == "earned"
    with _client() as client:
        auth = register(client, "Sin modelo")
        solve(client, auth, M01)
        attempt_id = client.get(f"{API}/progress/me/history").json()["items"][0]["attempt_id"]
        state = client.get(f"{MISSIONS_API}/attempts/{attempt_id}").json()["autonomy"]["state"]
        assert state == "not_earned"


def test_validation_without_model_keeps_the_base_reward() -> None:
    with _client() as client:
        auth = register(client, "Base")
        done = solve(client, auth, M01)
        assert done["summary"]["base_xp"] == 100
        assert done["summary"]["bonus_xp"] == 0
        assert done["summary"]["adaptive_bonus"]["status"] == "model_unavailable"
        validated_again = validate(client, auth, client.get(f"{API}/progress/me/history").json()["items"][0]["attempt_id"])
        assert validated_again.json()["already_completed"] is True
