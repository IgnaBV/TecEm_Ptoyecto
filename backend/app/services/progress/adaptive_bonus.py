"""Bonificaciones adaptativas (Fase 7, docs/CONTRACT_PHASE7.md §5).

El modelo adaptativo (Gradient Boosting) solo PREDICE cuantos intentos le costara al
estudiante la mision. La bonificacion la decide esta politica, independiente del modelo
y versionada (``POLICY_VERSION``), con tres componentes sobre la XP base de la mision:

- ``difficulty``: esfuerzo estimado. ``(intentos_predichos - 1) / 4 * 25 %``, maximo 25 %.
  Sin historial (arranque en frio) no se llama al modelo: se usa un previo del catalogo
  ``1 + (dificultad - 1) * 0,5`` intentos.
- ``catch_up``: ayuda a quien va detras en el ranking. Con 3 o mas estudiantes,
  ``20 % * max(0, 0,5 - standing) / 0,5`` (standing 0 = ultimo, 1 = primero): la mitad
  superior no recibe este componente.
- ``autonomy``: +5 % si la mision se completa sin ayuda sobre ella (``autonomy.py``, por
  mision y no por intento), con errores dentro del presupuesto ``max(2, objetivos)`` y con
  al menos una orden evaluada. Ver docs/CONTRACT_PHASE6_1.md §3.

Total limitado al 40 % y redondeado a multiplos de 5 XP. Solo se aplica en la primera
compleccion de cada mision (las repeticiones no dan XP), y solo si el modelo esta
cargado: sin modelo no hay bonificacion y se registra ``model_unavailable``.

Las caracteristicas salen del ``features_snapshot`` guardado AL EMPEZAR el intento,
asi que la prediccion nunca usa informacion del propio intento. Ninguna funcion hace
commit: lo hace el llamador.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.adaptive import AdaptiveReward
from app.models.mission import Mission, MissionAttempt
from app.models.progress import XpTransaction
from app.services.progress import adaptive_features, autonomy, compatibility
from app.services.ranking.leaderboard import RankingSnapshot

logger = logging.getLogger("rootquest.adaptive")

POLICY_VERSION = "1.1"
REASON_ADAPTIVE_BONUS = "adaptive_bonus"

DIFFICULTY_MAX = 0.25
DIFFICULTY_ATTEMPTS_FOR_MAX = 4.0  # intentos por encima de 1 que dan el maximo
CATCH_UP_MAX = 0.20
CATCH_UP_MIN_STUDENTS = 3
PERFORMANCE_BONUS = autonomy.BONUS_PCT  # componente de autonomia (+5 %)
TOTAL_CAP = 0.40
ROUNDING_STEP = 5


@dataclass(frozen=True)
class BonusBreakdown:
    """Desglose de la politica (fracciones de la XP base)."""

    status: str  # applied | no_bonus | model_unavailable | prediction_failed
    base_xp: int
    bonus_xp: int
    predicted_attempts: float | None
    source: str  # model | catalog_prior | none
    difficulty_pct: float
    catch_up_pct: float
    performance_pct: float
    total_pct: float
    ranking: RankingSnapshot | None
    model_version: str | None
    harmonized_features: dict[str, float] | None = None
    transformations: dict[str, str] = field(default_factory=dict)
    autonomy_facts: autonomy.AutonomyFacts | None = None

    def components(self) -> dict[str, Any]:
        facts = self.autonomy_facts
        return {
            "source": self.source,
            "difficulty_pct": self.difficulty_pct,
            "catch_up_pct": self.catch_up_pct,
            # Desde la politica 1.1 es el componente de autonomia (ver "autonomy").
            "performance_pct": self.performance_pct,
            "total_pct": self.total_pct,
            "autonomy": {
                "assisted": None if facts is None else facts.assisted,
                "errors": None if facts is None else facts.errors,
                "error_budget": None if facts is None else facts.error_budget,
                "commands": None if facts is None else facts.commands,
                "pct": self.performance_pct,
            },
            "features": self.harmonized_features,
            "transformations": self.transformations,
        }


def mission_prior_attempts(difficulty: int) -> float:
    """Intentos previstos sin historial, solo con la dificultad del catalogo."""
    return 1.0 + (max(1, min(5, difficulty)) - 1) * 0.5


def difficulty_component(predicted_attempts: float) -> float:
    extra = max(0.0, predicted_attempts - 1.0)
    return round(min(DIFFICULTY_MAX, extra / DIFFICULTY_ATTEMPTS_FOR_MAX * DIFFICULTY_MAX), 4)


def catch_up_component(ranking: RankingSnapshot | None) -> float:
    if ranking is None or ranking.total < CATCH_UP_MIN_STUDENTS:
        return 0.0
    gap = max(0.0, 0.5 - ranking.standing) / 0.5
    return round(CATCH_UP_MAX * gap, 4)


def to_bonus_xp(base_xp: int, total_pct: float) -> int:
    raw = base_xp * min(TOTAL_CAP, max(0.0, total_pct))
    return int(round(raw / ROUNDING_STEP)) * ROUNDING_STEP


def _predict(predictor: Any, features: dict[str, float]) -> float:
    result = predictor.predict(features)
    value = float(result["predicted_attempts"])
    if not 1.0 <= value <= 10.0:
        raise ValueError("prediccion fuera de [1, 10]")
    return value


def compute_bonus(
    *,
    base_xp: int,
    mission_difficulty: int,
    snapshot: dict[str, Any] | None,
    ranking: RankingSnapshot | None,
    predictor: Any | None,
    autonomy_facts: autonomy.AutonomyFacts | None = None,
    include_autonomy: bool = True,
) -> BonusBreakdown:
    """Aplica la politica. No toca la base de datos.

    ``autonomy_facts`` son los hechos de la MISION (``autonomy.facts_for``); sin ellos no hay
    componente de autonomia.
    """
    model_version = getattr(predictor, "version", None) if predictor is not None else None
    if predictor is None:
        return BonusBreakdown(
            status="model_unavailable", base_xp=base_xp, bonus_xp=0, predicted_attempts=None,
            source="none", difficulty_pct=0.0, catch_up_pct=0.0, performance_pct=0.0,
            total_pct=0.0, ranking=ranking, model_version=None,
        )

    features = (snapshot or {}).get("features") if isinstance(snapshot, dict) else None
    ready = bool((snapshot or {}).get("ready")) if isinstance(snapshot, dict) else False
    harmonized = compatibility.harmonize(features) if ready and isinstance(features, dict) else None

    source = "catalog_prior"
    predicted: float = mission_prior_attempts(mission_difficulty)
    transformations: dict[str, str] = {}
    if harmonized is not None:
        try:
            predicted = _predict(predictor, harmonized.features)
            source = "model"
            transformations = harmonized.transformations
        except Exception:  # noqa: BLE001 - la recompensa base nunca depende del modelo
            logger.exception("Fallo de la prediccion adaptativa; no se aplica bonificacion")
            return BonusBreakdown(
                status="prediction_failed", base_xp=base_xp, bonus_xp=0, predicted_attempts=None,
                source="none", difficulty_pct=0.0, catch_up_pct=0.0, performance_pct=0.0,
                total_pct=0.0, ranking=ranking, model_version=_opt_str(model_version),
                harmonized_features=harmonized.features,
            )

    difficulty_pct = difficulty_component(predicted)
    catch_up_pct = catch_up_component(ranking)
    performance_pct = (
        autonomy_facts.pct() if include_autonomy and autonomy_facts is not None else 0.0
    )
    total_pct = round(min(TOTAL_CAP, difficulty_pct + catch_up_pct + performance_pct), 4)
    bonus_xp = to_bonus_xp(base_xp, total_pct)
    return BonusBreakdown(
        status="applied" if bonus_xp > 0 else "no_bonus",
        base_xp=base_xp,
        bonus_xp=bonus_xp,
        predicted_attempts=round(predicted, 4),
        source=source,
        difficulty_pct=difficulty_pct,
        catch_up_pct=catch_up_pct,
        performance_pct=performance_pct,
        total_pct=total_pct,
        ranking=ranking,
        model_version=_opt_str(model_version),
        harmonized_features=harmonized.features if harmonized is not None else None,
        transformations=transformations,
        autonomy_facts=autonomy_facts if include_autonomy else None,
    )


def _opt_str(value: Any) -> str | None:
    return None if value is None else str(value)


def adaptive_bonus_key(user_id: int, mission_id: str) -> str:
    return f"{REASON_ADAPTIVE_BONUS}:{user_id}:{mission_id}"


def award(
    db: Session,
    attempt: MissionAttempt,
    *,
    ranking: RankingSnapshot | None,
    predictor: Any | None,
    now: datetime,
) -> BonusBreakdown:
    """Calcula y registra la bonificacion de un intento recien completado (sin commit).

    Idempotente: la unicidad de ``adaptive_rewards.attempt_id`` y de la ``operation_key``
    impide entregar dos veces la bonificacion de la misma mision.
    """
    mission = db.get(Mission, attempt.mission_id)
    if mission is None:
        raise ValueError(f"la mision {attempt.mission_id!r} no existe en el catalogo")
    # Autonomia a nivel de mision (todos los intentos no repetidos). Un repetido no cobra.
    facts = None if attempt.is_replay else autonomy.facts_for(db, attempt)
    breakdown = compute_bonus(
        base_xp=mission.xp_reward,
        mission_difficulty=mission.difficulty,
        snapshot=attempt.features_snapshot,
        ranking=ranking,
        predictor=predictor,
        autonomy_facts=facts,
    )
    try:
        with db.begin_nested():
            db.add(
                AdaptiveReward(
                    user_id=attempt.user_id,
                    mission_id=attempt.mission_id,
                    attempt_id=attempt.id,
                    status=breakdown.status,
                    base_xp=breakdown.base_xp,
                    bonus_xp=breakdown.bonus_xp,
                    predicted_attempts=breakdown.predicted_attempts,
                    ranking_position=ranking.position if ranking else None,
                    ranking_total=ranking.total if ranking else None,
                    ranking_percentile=ranking.standing if ranking else None,
                    components=breakdown.components(),
                    model_version=breakdown.model_version,
                    policy_version=POLICY_VERSION,
                    created_at=now,
                )
            )
            if breakdown.bonus_xp > 0:
                db.add(
                    XpTransaction(
                        user_id=attempt.user_id,
                        mission_id=attempt.mission_id,
                        attempt_id=attempt.id,
                        amount=breakdown.bonus_xp,
                        reason=REASON_ADAPTIVE_BONUS,
                        operation_key=adaptive_bonus_key(attempt.user_id, attempt.mission_id),
                        created_at=now,
                    )
                )
            db.flush()
    except IntegrityError:
        logger.info("Bonificacion adaptativa ya registrada para el intento %s", attempt.id)
        return BonusBreakdown(
            status="no_bonus", base_xp=breakdown.base_xp, bonus_xp=0,
            predicted_attempts=breakdown.predicted_attempts, source=breakdown.source,
            difficulty_pct=0.0, catch_up_pct=0.0, performance_pct=0.0, total_pct=0.0,
            ranking=ranking, model_version=breakdown.model_version,
        )
    return breakdown


def preview(
    db: Session,
    user_id: int,
    mission_id: str,
    *,
    ranking: RankingSnapshot | None,
    predictor: Any | None,
    before: datetime,
) -> BonusBreakdown | None:
    """Bonificacion estimada si el estudiante empezara ahora ``mission_id``.

    No incluye el componente de autonomia (depende de como se resuelva el intento).
    """
    mission = db.get(Mission, mission_id)
    if mission is None:
        return None
    report = adaptive_features.compute_features(
        db, user_id, before=before, next_mission_id=mission_id
    )
    return compute_bonus(
        base_xp=mission.xp_reward,
        mission_difficulty=mission.difficulty,
        snapshot=report.to_dict(),
        ranking=ranking,
        predictor=predictor,
        include_autonomy=False,
    )


def history(db: Session, user_id: int, limit: int = 50) -> list[tuple[AdaptiveReward, str]]:
    rows = db.execute(
        select(AdaptiveReward, Mission.title)
        .join(Mission, Mission.id == AdaptiveReward.mission_id)
        .where(AdaptiveReward.user_id == user_id)
        .order_by(AdaptiveReward.created_at.desc(), AdaptiveReward.id.desc())
        .limit(limit)
    ).all()
    return [(row[0], row[1]) for row in rows]
