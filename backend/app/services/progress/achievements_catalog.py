"""Catalogo declarativo de logros (docs/CONTRACT_PHASE6.md §7). Solo datos, sin evaluacion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AchievementSpec:
    """Logro del catalogo: no da XP y se evalua en la transaccion de validacion."""

    id: str
    title: str
    description: str
    position: int


ACHIEVEMENTS: tuple[AchievementSpec, ...] = (
    AchievementSpec("primer-paso", "Primer paso", "Completa tu primera misión.", 1),
    AchievementSpec(
        "explorador",
        "Explorador",
        "Completa todas las misiones disponibles del capítulo 1.",
        2,
    ),
    AchievementSpec(
        "organizador",
        "Organizador",
        "Completa todas las misiones disponibles del capítulo 2.",
        3,
    ),
    AchievementSpec(
        "sin-errores",
        "Sin errores",
        "Completa una misión sin ningún comando fallido.",
        4,
    ),
    AchievementSpec(
        "constancia",
        "Constancia",
        "Completa misiones en tres días distintos.",
        5,
    ),
    AchievementSpec(
        "maestro-terminal",
        "Maestro de terminal",
        "Completa todas las misiones disponibles.",
        6,
    ),
)
