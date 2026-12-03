"""Fase 7: ranking, compatibilidad de datos y bonificaciones adaptativas (docs/CONTRACT_PHASE7.md)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import BACKEND_DIR
from app.database import session as db_session
from app.main import create_app
from app.models.adaptive import AdaptiveReward
from app.models.progress import XpTransaction
from app.services.ai.registry import get_ai_registry
from app.services.progress import adaptive_bonus, autonomy, compatibility
from app.services.ranking.leaderboard import RankingSnapshot, _standing
from tests.ai_fakes import FakeAdaptivePredictor, make_registry
from tests.missions_support import API, csrf, register, solve

REPO_ROOT = BACKEND_DIR.parent


@contextmanager
def app_clients(n: int, adaptive: Any | None = None) -> Iterator[list[TestClient]]:
    """``n`` clientes (uno por estudiante) sobre la misma app y el mismo registro de IA."""
    app = create_app()
    registry = make_registry(adaptive=adaptive)
    app.dependency_overrides[get_ai_registry] = lambda: registry
    clients = [TestClient(app) for _ in range(n)]
    for client in clients:
        client.__enter__()
    try:
        yield clients
    finally:
        for client in clients:
            client.__exit__(None, None, None)


# ---------------------------------------------------------------------------
# Politica de bonificaciones (unidad)
# ---------------------------------------------------------------------------
def test_difficulty_component_is_capped_and_never_negative() -> None:
    assert adaptive_bonus.difficulty_component(1.0) == 0.0
    assert adaptive_bonus.difficulty_component(0.5) == 0.0
    assert adaptive_bonus.difficulty_component(3.0) == pytest.approx(0.125)
    assert adaptive_bonus.difficulty_component(5.0) == pytest.approx(0.25)
    assert adaptive_bonus.difficulty_component(10.0) == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("position", "total", "expected"),
    [
        (1, 2, 0.0),  # menos de 3 estudiantes: sin componente de ranking
        (1, 10, 0.0),  # primero
        (5, 9, 0.0),  # mitad exacta
        (9, 9, 0.20),  # ultimo
        (7, 9, 0.10),  # standing 0.25 -> la mitad del maximo
    ],
)
def test_catch_up_helps_only_the_lower_half(position: int, total: int, expected: float) -> None:
    ranking = RankingSnapshot(position=position, total=total, standing=_standing(position, total))
    assert adaptive_bonus.catch_up_component(ranking) == pytest.approx(expected, abs=1e-4)


def test_catch_up_without_ranking_is_zero() -> None:
    assert adaptive_bonus.catch_up_component(None) == 0.0


def test_autonomy_component_requires_no_assistance_budget_and_commands() -> None:
    # Politica 1.1 (docs/CONTRACT_PHASE6_1.md §3.3): por mision, no por precision.
    assert autonomy.autonomy_component(False, 2, 2, 4) == adaptive_bonus.PERFORMANCE_BONUS
    assert autonomy.autonomy_component(False, 0, 2, 1) == adaptive_bonus.PERFORMANCE_BONUS
    assert autonomy.autonomy_component(False, 3, 2, 10) == 0.0  # supera el presupuesto
    assert autonomy.autonomy_component(True, 0, 2, 4) == 0.0  # ayuda sobre la mision
    assert autonomy.autonomy_component(False, 0, 2, 0) == 0.0  # sin ordenes evaluadas


def test_bonus_is_rounded_to_five_and_capped_at_forty_percent() -> None:
    assert adaptive_bonus.to_bonus_xp(100, 0.12) == 10
    assert adaptive_bonus.to_bonus_xp(100, 0.13) == 15
    assert adaptive_bonus.to_bonus_xp(250, 0.99) == 100  # 40 % de 250
    assert adaptive_bonus.to_bonus_xp(100, -1.0) == 0


def test_without_model_there_is_no_bonus() -> None:
    result = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=5, snapshot=None,
        ranking=RankingSnapshot(position=9, total=9, standing=0.0), predictor=None,
    )
    assert result.status == "model_unavailable"
    assert result.bonus_xp == 0


def test_cold_start_uses_catalog_prior_and_does_not_call_the_model() -> None:
    fake = FakeAdaptivePredictor()
    result = adaptive_bonus.compute_bonus(
        base_xp=250, mission_difficulty=5, snapshot={"ready": False, "features": {}},
        ranking=None, predictor=fake,
    )
    assert fake.calls == []
    assert result.source == "catalog_prior"
    assert result.predicted_attempts == pytest.approx(3.0)
    assert result.difficulty_pct == pytest.approx(0.125)
    assert result.bonus_xp == 30  # 12,5 % de 250 = 31,25 -> 30


def test_ready_history_calls_the_model_with_harmonized_features() -> None:
    fake = FakeAdaptivePredictor()
    snapshot = {
        "ready": True,
        "features": {
            "missions_completed": 6, "accuracy": 0.9, "average_attempts": 1.5,
            "average_time_seconds": 12.0, "current_streak": 6, "difficulty": 3,
            "progress_rate": 0.5,
        },
    }
    result = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=3, snapshot=snapshot, ranking=None, predictor=fake,
    )
    assert result.source == "model"
    sent = fake.calls[0]
    assert sent["missions_completed"] == 20  # 6 de 12 -> 20 de 40
    assert sent["progress_rate"] == 0.5
    assert sent["average_time_seconds"] == 30.0  # recortado al minimo del generador
    assert sent["current_streak"] == 6
    assert result.predicted_attempts == pytest.approx(3.1)
    assert result.bonus_xp == adaptive_bonus.to_bonus_xp(100, result.total_pct)


def test_a_failing_model_never_blocks_the_base_reward() -> None:
    fake = FakeAdaptivePredictor(fail=RuntimeError("boom"))
    snapshot = {
        "ready": True,
        "features": {
            "missions_completed": 1, "accuracy": 1.0, "average_attempts": 1.0,
            "average_time_seconds": 60.0, "current_streak": 1, "difficulty": 1,
            "progress_rate": 0.0833,
        },
    }
    result = adaptive_bonus.compute_bonus(
        base_xp=100, mission_difficulty=1, snapshot=snapshot, ranking=None, predictor=fake,
    )
    assert result.status == "prediction_failed"
    assert result.bonus_xp == 0


# ---------------------------------------------------------------------------
# Compatibilidad datos reales / sinteticos
# ---------------------------------------------------------------------------
def test_harmonize_requires_every_feature() -> None:
    assert compatibility.harmonize({"missions_completed": 1}) is None
    assert compatibility.harmonize({name: None for name in compatibility.FEATURES}) is None


def test_harmonize_clips_to_generator_ranges() -> None:
    result = compatibility.harmonize(
        {
            "missions_completed": 12, "accuracy": 1.2, "average_attempts": 0.5,
            "average_time_seconds": 99999.0, "current_streak": 50, "difficulty": 9,
            "progress_rate": 1.0,
        }
    )
    assert result is not None
    assert result.features == {
        "missions_completed": 40, "accuracy": 1.0, "average_attempts": 1.0,
        "average_time_seconds": 1800.0, "current_streak": 40, "difficulty": 5,
        "progress_rate": 1.0,
    }
    assert "average_time_seconds" in result.transformations


def test_training_distribution_reads_the_real_train_split() -> None:
    distribution = compatibility.training_distribution(REPO_ROOT)
    assert distribution is not None
    assert set(distribution) == set(compatibility.FEATURES)
    difficulty = distribution["difficulty"]
    assert difficulty.minimum == 1 and difficulty.maximum == 5
    assert distribution["missions_completed"].count > 2000

    checks = compatibility.check_against_training(
        {**{name: distribution[name].median for name in compatibility.FEATURES}, "average_time_seconds": 1e6},
        distribution,
    )
    statuses = {check.name: check.status for check in checks}
    assert statuses["average_time_seconds"] == "out_of_distribution"
    assert statuses["difficulty"] == "in_distribution"


def test_training_distribution_missing_file_is_none(tmp_path: Path) -> None:
    assert compatibility.training_distribution(tmp_path) is None


# ---------------------------------------------------------------------------
# API de ranking
# ---------------------------------------------------------------------------
def test_ranking_requires_a_session(client: TestClient) -> None:
    assert client.get(f"{API}/ranking").status_code == 401


def test_ranking_orders_students_and_hides_private_data() -> None:
    with app_clients(3) as (first, second, third):
        a = register(first, "Ana Ranking")
        b = register(second, "Beto Ranking")
        c = register(third, "Carla Ranking")
        solve(first, a, "m01-primera-terminal")
        solve(first, a, "m02-explorador")
        solve(second, b, "m01-primera-terminal")

        response = third.get(f"{API}/ranking", params={"limit": 100})
        assert response.status_code == 200
        body = response.json()
        text = response.text
        for auth in (a, b, c):
            assert auth["user"]["email"] not in text
        assert "user_id" not in text and "password" not in text

        # La BD de tests es compartida: puede haber mas de 100 estudiantes, asi que cada
        # usuario se localiza por su propio bloque `me` (no depende de la primera pagina).
        me_a = first.get(f"{API}/ranking", params={"limit": 1}).json()["me"]
        me_b = second.get(f"{API}/ranking", params={"limit": 1}).json()["me"]
        me = body["me"]
        assert me_a["position"] < me_b["position"] < me["position"]
        assert me_a["xp_total"] == 200 and me_b["xp_total"] == 100 and me["xp_total"] == 0
        assert me_a["missions_completed"] == 2
        assert me["is_me"] is True
        assert all(not row["is_me"] for row in body["items"] if row["username"] != c["user"]["username"])

        assert me["username"] == c["user"]["username"]
        assert me["xp_to_next_position"] is not None and me["xp_to_next_position"] >= 1
        assert 0.0 <= me["standing"] <= 1.0
        assert body["total"] >= 3


def test_ranking_pagination_is_bounded(client: TestClient) -> None:
    register(client, "Paginado")
    assert client.get(f"{API}/ranking", params={"limit": 0}).status_code == 422
    assert client.get(f"{API}/ranking", params={"limit": 101}).status_code == 422
    page = client.get(f"{API}/ranking", params={"limit": 1}).json()
    assert len(page["items"]) == 1


# ---------------------------------------------------------------------------
# Bonificacion al completar misiones (integracion)
# ---------------------------------------------------------------------------
def _ledger(user_id: int) -> list[tuple[str, int, str]]:
    with db_session.SessionLocal() as db:
        rows = db.scalars(
            select(XpTransaction).where(XpTransaction.user_id == user_id).order_by(XpTransaction.id)
        ).all()
        return [(row.reason, row.amount, row.mission_id) for row in rows]


def test_completion_with_model_adds_a_separate_bonus_entry() -> None:
    fake = FakeAdaptivePredictor()
    with app_clients(1, adaptive=fake) as (client,):
        auth = register(client, "Bonificada")
        user_id = auth["user"]["id"]
        first = solve(client, auth, "m01-primera-terminal")["summary"]

        bonus = first["adaptive_bonus"]
        assert bonus is not None
        assert bonus["source"] == "catalog_prior"  # primera mision: sin historial
        assert first["base_xp"] == 100
        assert first["xp_awarded"] == first["base_xp"] + first["bonus_xp"]
        assert first["bonus_xp"] == bonus["bonus_xp"]
        assert bonus["performance_pct"] == pytest.approx(0.05)  # resuelta sin pistas ni errores
        assert first["bonus_xp"] == adaptive_bonus.to_bonus_xp(100, bonus["total_pct"])

        second = solve(client, auth, "m02-explorador")["summary"]
        assert second["adaptive_bonus"]["source"] == "model"
        assert fake.calls and fake.calls[-1]["missions_completed"] == 3  # 1 de 12 -> 3 de 40

        ledger = _ledger(user_id)
        reasons = [reason for reason, _, _ in ledger]
        assert reasons.count("mission_completion") == 2
        total = sum(amount for _, amount, _ in ledger)
        progress = client.get(f"{API}/progress/me").json()
        assert progress["xp_total"] == total == second["xp_total"]


def test_replays_and_revalidation_never_pay_the_bonus_twice() -> None:
    fake = FakeAdaptivePredictor()
    with app_clients(1, adaptive=fake) as (client,):
        auth = register(client, "Sin doble bono")
        user_id = auth["user"]["id"]
        done = solve(client, auth, "m01-primera-terminal")
        attempt_id = client.get(f"{API}/progress/me/history").json()["items"][0]["attempt_id"]

        again = client.post(f"{API}/missions/attempts/{attempt_id}/validate", headers=csrf(auth))
        assert again.status_code == 200
        assert again.json()["already_completed"] is True
        assert again.json()["summary"]["bonus_xp"] == done["summary"]["bonus_xp"]

        replay = solve(client, auth, "m01-primera-terminal")["summary"]
        assert replay["xp_awarded"] == 0 and replay["bonus_xp"] == 0
        assert replay["adaptive_bonus"] is None

        with db_session.SessionLocal() as db:
            rewards = db.scalars(select(AdaptiveReward).where(AdaptiveReward.user_id == user_id)).all()
        assert len(rewards) == 1
        assert [r for r, _, _ in _ledger(user_id)].count("adaptive_bonus") <= 1


def test_without_model_the_decision_is_recorded_as_unavailable() -> None:
    with app_clients(1, adaptive=None) as (client,):
        auth = register(client, "Sin modelo")
        summary = solve(client, auth, "m01-primera-terminal")["summary"]
        assert summary["xp_awarded"] == 100
        assert summary["bonus_xp"] == 0
        assert summary["adaptive_bonus"]["status"] == "model_unavailable"


# ---------------------------------------------------------------------------
# Progreso adaptativo y analitica
# ---------------------------------------------------------------------------
def test_adaptive_overview_and_analytics_require_a_session(client: TestClient) -> None:
    assert client.get(f"{API}/progress/me/adaptive").status_code == 401
    assert client.get(f"{API}/progress/me/analytics").status_code == 401


def test_adaptive_overview_shows_preview_and_history() -> None:
    fake = FakeAdaptivePredictor()
    with app_clients(1, adaptive=fake) as (client,):
        auth = register(client, "Vista adaptativa")
        empty = client.get(f"{API}/progress/me/adaptive").json()
        assert empty["model_available"] is True
        assert empty["next_mission"]["id"] == "m01-primera-terminal"
        assert empty["preview"]["source"] == "catalog_prior"
        assert empty["preview"]["performance_pct"] == 0.0
        assert empty["history"] == []

        solve(client, auth, "m01-primera-terminal")
        after = client.get(f"{API}/progress/me/adaptive").json()
        assert after["next_mission"]["id"] == "m02-explorador"
        assert after["preview"]["source"] == "model"
        assert len(after["history"]) == 1
        assert after["history"][0]["mission_id"] == "m01-primera-terminal"
        assert after["total_bonus_xp"] == after["history"][0]["bonus"]["bonus_xp"]
        assert after["ranking"]["total"] >= 1


def test_analytics_series_add_up_to_the_ledger() -> None:
    with app_clients(1, adaptive=FakeAdaptivePredictor()) as (client,):
        auth = register(client, "Analitica")
        solve(client, auth, "m01-primera-terminal")
        solve(client, auth, "m02-explorador")
        body = client.get(f"{API}/progress/me/analytics").json()
        xp_total = client.get(f"{API}/progress/me").json()["xp_total"]

        assert body["xp_timeline"][-1]["cumulative"] == xp_total
        assert sum(point["xp"] for point in body["xp_timeline"]) == xp_total
        assert sum(body["xp_by_reason"].values()) == xp_total
        assert body["status_counts"]["completed"] == 2
        assert len(body["missions"]) == 12
        done = [item for item in body["missions"] if item["completed"]]
        assert {item["mission_id"] for item in done} == {"m01-primera-terminal", "m02-explorador"}
        assert all(item["best_seconds"] is not None for item in done)
        assert body["commands"]["success"] >= 2


# ---------------------------------------------------------------------------
# Laboratorio IA: datasets e insights
# ---------------------------------------------------------------------------
def test_ai_datasets_and_insights_without_reports(client: TestClient) -> None:
    datasets = client.get(f"{API}/ai/datasets")
    assert datasets.status_code == 200
    assert datasets.json() == {"educational": None, "adaptive": None}
    insights = client.get(f"{API}/ai/adaptive/insights")
    assert insights.status_code == 200
    assert insights.json()["feature_importance"] == {}


def test_ai_datasets_and_insights_with_real_reports() -> None:
    from app.core.config import Settings, get_settings

    settings = Settings(ML_REPORTS_DIR=str(REPO_ROOT / "machine_learning" / "reports"))
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        datasets = client.get(f"{API}/ai/datasets").json()
        assert datasets["educational"]["records"] == 1200
        assert len(datasets["educational"]["intents"]) == 10
        assert datasets["adaptive"]["synthetic"] is True
        assert datasets["adaptive"]["students"] == 340
        text = client.get(f"{API}/ai/datasets").text
        assert "authored_base" in text  # agregados de procedencia, nunca frases

        insights = client.get(f"{API}/ai/adaptive/insights").json()
        importance = insights["feature_importance"]
        assert max(importance, key=importance.get) in {"difficulty", "accuracy"}
        assert len(insights["training_distribution"]) == 7
        assert insights["compatibility"]["feature_status"]["progress_rate"] == "scale_mismatch"


# ---------------------------------------------------------------------------
# Modelo adaptativo REAL (se omite si no se han entrenado los artefactos)
# ---------------------------------------------------------------------------
REAL_MODELS = REPO_ROOT / "machine_learning" / "trained_models"


@pytest.mark.skipif(
    not (REAL_MODELS / "adaptive_model.joblib").is_file(),
    reason="modelo adaptativo no entrenado (scripts/train-models.ps1)",
)
def test_real_gradient_boosting_model_accepts_harmonized_real_features() -> None:
    from machine_learning.adaptive_model.inference import AdaptivePredictor

    predictor = AdaptivePredictor.from_files(
        model_path=REAL_MODELS / "adaptive_model.joblib",
        metadata_path=REAL_MODELS / "adaptive_metadata.json",
    )
    with app_clients(1, adaptive=predictor) as (client,):
        auth = register(client, "Modelo real")
        solve(client, auth, "m01-primera-terminal")
        summary = solve(client, auth, "m02-explorador")["summary"]
        bonus = summary["adaptive_bonus"]
        assert bonus["status"] in {"applied", "no_bonus"}
        assert bonus["source"] == "model"
        assert 1.0 <= bonus["predicted_attempts"] <= 10.0
        assert bonus["model_version"] == predictor.version
        assert 0 <= summary["bonus_xp"] <= 40  # 40 % de 100 como maximo


# ---------------------------------------------------------------------------
# Fase 9: cabeceras de seguridad
# ---------------------------------------------------------------------------
def test_security_headers_on_api_responses(client: TestClient) -> None:
    for response in (client.get(f"{API}/health"), client.get(f"{API}/ranking")):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cache-Control"] == "no-store"
