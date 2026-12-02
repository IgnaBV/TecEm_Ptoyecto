"""Niveles de experiencia (docs/CONTRACT_PHASE6.md §6).

El nivel se calcula a partir de la XP total (suma del libro ``xp_transactions``);
nunca se guarda. La tabla es una constante: no depende de la base de datos.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LevelSpec:
    """Escalon de la tabla de niveles."""

    level: int
    title: str
    min_xp: int


LEVELS: tuple[LevelSpec, ...] = (
    LevelSpec(1, "Aprendiz", 0),
    LevelSpec(2, "Explorador", 200),
    LevelSpec(3, "Operador", 500),
    LevelSpec(4, "Especialista", 900),
    LevelSpec(5, "Administrador", 1500),
    LevelSpec(6, "Maestro de terminal", 2000),
)


@dataclass(frozen=True)
class LevelInfo:
    """Situacion de un estudiante en la escala de niveles.

    ``next_level_title`` es el titulo del siguiente nivel. ``progress`` va de 0 a 1 (4 decimales). En el nivel maximo
    ``next_level_xp`` y ``xp_to_next`` valen None y ``progress`` vale 1.0.
    """

    level: int
    title: str
    xp_total: int
    current_level_min_xp: int
    next_level_xp: int | None
    next_level_title: str | None
    xp_to_next: int | None
    progress: float
    is_max: bool


def level_for(xp: int) -> LevelInfo:
    """Nivel correspondiente a ``xp`` (>= 0)."""
    if xp < 0:
        raise ValueError("la XP total no puede ser negativa")
    index = 0
    for position, spec in enumerate(LEVELS):
        if xp >= spec.min_xp:
            index = position
    current = LEVELS[index]

    if index == len(LEVELS) - 1:
        return LevelInfo(
            level=current.level,
            title=current.title,
            xp_total=xp,
            current_level_min_xp=current.min_xp,
            next_level_xp=None,
            next_level_title=None,
            xp_to_next=None,
            progress=1.0,
            is_max=True,
        )

    following = LEVELS[index + 1]
    span = following.min_xp - current.min_xp
    return LevelInfo(
        level=current.level,
        title=current.title,
        xp_total=xp,
        current_level_min_xp=current.min_xp,
        next_level_xp=following.min_xp,
        next_level_title=following.title,
        xp_to_next=following.min_xp - xp,
        progress=round((xp - current.min_xp) / span, 4),
        is_max=False,
    )
