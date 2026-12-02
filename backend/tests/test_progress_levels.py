"""Niveles (docs/CONTRACT_PHASE6.md §6)."""

from __future__ import annotations

import pytest

from app.services.missions.catalog import MISSIONS
from app.services.progress.levels import LEVELS, level_for


@pytest.mark.parametrize(
    ("xp", "level", "title"),
    [
        (0, 1, "Aprendiz"),
        (199, 1, "Aprendiz"),
        (200, 2, "Explorador"),
        (1999, 5, "Administrador"),
        (2000, 6, "Maestro de terminal"),
        (5000, 6, "Maestro de terminal"),
    ],
)
def test_level_boundaries(xp: int, level: int, title: str) -> None:
    info = level_for(xp)
    assert info.level == level
    assert info.title == title
    assert info.xp_total == xp


def test_table_matches_contract() -> None:
    assert [(s.level, s.title, s.min_xp) for s in LEVELS] == [
        (1, "Aprendiz", 0),
        (2, "Explorador", 200),
        (3, "Operador", 500),
        (4, "Especialista", 900),
        (5, "Administrador", 1500),
        (6, "Maestro de terminal", 2000),
    ]


def test_first_level_progress_and_next() -> None:
    info = level_for(100)
    assert info.current_level_min_xp == 0
    assert info.next_level_xp == 200
    assert info.next_level_title == "Explorador"
    assert info.xp_to_next == 100
    assert info.progress == 0.5
    assert info.is_max is False


def test_progress_near_next_level() -> None:
    info = level_for(1999)
    assert info.next_level_xp == 2000
    assert info.next_level_title == "Maestro de terminal"
    assert info.xp_to_next == 1
    assert info.progress == 0.998


def test_max_level_has_no_next() -> None:
    info = level_for(2000)
    assert info.is_max is True
    assert info.next_level_xp is None
    assert info.next_level_title is None
    assert info.xp_to_next is None
    assert info.progress == 1.0
    assert level_for(9999).progress == 1.0


def test_negative_xp_is_rejected() -> None:
    with pytest.raises(ValueError):
        level_for(-1)


def test_max_level_is_reachable_with_catalog_xp() -> None:
    total = sum(mission.xp_reward for mission in MISSIONS)
    assert total == 2000
    info = level_for(total)
    assert info.level == 6
    assert info.is_max is True
