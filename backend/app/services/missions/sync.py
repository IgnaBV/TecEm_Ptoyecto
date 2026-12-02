"""Sincronizacion idempotente del catalogo de codigo con las tablas ``missions`` y ``achievements``.

Contrato (docs/CONTRACT_PHASE6.md §2): upsert por id, nunca borra. Un elemento que ya no
esta en el codigo queda con ``available = False``. Se llama al arrancar, tras migrar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mission import Mission
from app.models.progress import Achievement
from app.services.lab.limits import utc_now
from app.services.missions.catalog import CATALOG_VERSION, MISSIONS
from app.services.progress.achievements_catalog import ACHIEVEMENTS


@dataclass(frozen=True)
class SyncResult:
    """Cambios aplicados en una pasada (filas de ambas tablas)."""

    inserted: int
    updated: int
    retired: int


def _apply(row: Any, values: dict[str, Any]) -> bool:
    """Copia ``values`` a ``row``; devuelve True si algo cambio."""
    changed = False
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed = True
    return changed


def sync_catalog(db: Session) -> SyncResult:
    """Sincroniza misiones y logros con el codigo y hace commit. Es idempotente."""
    now = utc_now()
    inserted = updated = retired = 0

    seen_missions: set[str] = set()
    for spec in MISSIONS:
        seen_missions.add(spec.id)
        values: dict[str, Any] = {
            "chapter": spec.chapter,
            "position": spec.position,
            "title": spec.title,
            "summary": spec.summary,
            "difficulty": spec.difficulty,
            "xp_reward": spec.xp_reward,
            "available": spec.available,
            "catalog_version": CATALOG_VERSION,
        }
        row = db.get(Mission, spec.id)
        if row is None:
            db.add(Mission(id=spec.id, updated_at=now, **values))
            inserted += 1
        elif _apply(row, values):
            row.updated_at = now
            updated += 1
    for row in db.scalars(select(Mission).where(Mission.id.not_in(sorted(seen_missions)))):
        if row.available:
            row.available = False
            row.updated_at = now
            retired += 1

    seen_achievements: set[str] = set()
    for spec_achievement in ACHIEVEMENTS:
        seen_achievements.add(spec_achievement.id)
        values = {
            "title": spec_achievement.title,
            "description": spec_achievement.description,
            "position": spec_achievement.position,
            "available": True,
        }
        achievement = db.get(Achievement, spec_achievement.id)
        if achievement is None:
            db.add(Achievement(id=spec_achievement.id, updated_at=now, **values))
            inserted += 1
        elif _apply(achievement, values):
            achievement.updated_at = now
            updated += 1
    for achievement in db.scalars(
        select(Achievement).where(Achievement.id.not_in(sorted(seen_achievements)))
    ):
        if achievement.available:
            achievement.available = False
            achievement.updated_at = now
            retired += 1

    db.commit()
    return SyncResult(inserted=inserted, updated=updated, retired=retired)
