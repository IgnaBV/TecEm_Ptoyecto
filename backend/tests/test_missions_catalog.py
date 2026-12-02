"""Catalogo de misiones (docs/CONTRACT_PHASE6.md §3): datos, pistas, rutas y prerrequisitos.

Son pruebas puras sobre datos: no ejecutan ninguna orden ni evaluan condiciones.
"""

from __future__ import annotations

import posixpath
import re
from collections import Counter

import pytest

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.missions.catalog import (
    CATALOG_VERSION,
    CHAPTER_TITLES,
    HOME,
    MISSIONS,
    get_mission,
)
from app.services.missions.conditions import (
    CommandSucceeded,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)
from app.services.progress.achievements_catalog import ACHIEVEMENTS

ROOT_LEVEL_PARENTS = {"/", "/home", HOME}
CONDITION_TYPES = (PathExists, PathAbsent, FileContentEquals, CwdIs, CommandSucceeded, Visited)


def _condition_paths(mission) -> list[str]:  # type: ignore[no-untyped-def]
    paths: list[str] = []
    for objective in mission.objectives:
        for condition in objective.conditions:
            if isinstance(condition, CommandSucceeded):
                if condition.target is not None:
                    paths.append(condition.target)
            else:
                paths.append(condition.path)
    return paths


def test_there_are_twelve_missions_with_unique_ids_and_positions_one_to_twelve() -> None:
    assert len(MISSIONS) == 12
    ids = [mission.id for mission in MISSIONS]
    assert len(set(ids)) == 12
    assert sorted(mission.position for mission in MISSIONS) == list(range(1, 13))
    assert CATALOG_VERSION == 1


def test_chapters_have_four_missions_each_and_titles_exist() -> None:
    counts = Counter(mission.chapter for mission in MISSIONS)
    assert counts == {1: 4, 2: 4, 3: 4}
    assert set(CHAPTER_TITLES) == {1, 2, 3}


def test_difficulty_is_in_the_adaptive_scale_and_xp_totals_2000() -> None:
    assert all(1 <= mission.difficulty <= 5 for mission in MISSIONS)
    assert all(mission.xp_reward > 0 for mission in MISSIONS)
    assert sum(mission.xp_reward for mission in MISSIONS) == 2000


def test_prerequisites_form_a_linear_chain_without_cycles() -> None:
    by_id = {mission.id: mission for mission in MISSIONS}
    ordered = sorted(MISSIONS, key=lambda mission: mission.position)
    assert ordered[0].prerequisites == ()
    for previous, current in zip(ordered, ordered[1:], strict=False):
        assert current.prerequisites == (previous.id,)
    for mission in MISSIONS:
        for prerequisite in mission.prerequisites:
            assert prerequisite in by_id
    # Sin ciclos: seguir la cadena desde cualquier mision termina en la primera.
    for mission in MISSIONS:
        seen: set[str] = set()
        current = mission
        while current.prerequisites:
            assert current.id not in seen
            seen.add(current.id)
            current = by_id[current.prerequisites[0]]
        assert current.position == 1


def test_every_mission_has_exactly_three_hints_and_its_texts_are_filled() -> None:
    for mission in MISSIONS:
        assert len(mission.hints) == 3, mission.id
        assert all(hint.strip() for hint in mission.hints), mission.id
        assert mission.summary.strip() and mission.description.strip(), mission.id
        assert mission.learning_goals.strip(), mission.id
        assert len(mission.summary) <= 300 and len(mission.title) <= 120, mission.id
        assert mission.objectives, mission.id


def test_hints_never_reveal_the_full_order_of_a_mission() -> None:
    """La pista 3 usa solo sintaxis generica: no aparece 'comando nombre' real de la mision."""
    for mission in MISSIONS:
        hint_three = mission.hints[2]
        assert re.search(r"[A-ZÁÉÍÓÚÑ]{4,}", hint_three), (mission.id, hint_three)
        for hint in mission.hints:
            assert HOME not in hint, (mission.id, hint)
        for path in _condition_paths(mission):
            name = posixpath.basename(path)
            for command in mission.commands:
                assert f"{command} {name}" not in hint_three, (mission.id, command, name)
                assert f"{command} {path}" not in hint_three, (mission.id, command, path)


def test_every_command_used_by_a_mission_exists_in_the_simulator() -> None:
    for mission in MISSIONS:
        for command in mission.commands:
            assert command in COMMAND_REGISTRY, (mission.id, command)
    for mission in MISSIONS:
        for objective in mission.objectives:
            for condition in objective.conditions:
                if isinstance(condition, CommandSucceeded):
                    assert condition.command in COMMAND_REGISTRY


def test_initial_filesystem_paths_are_under_home_and_parents_come_first() -> None:
    for mission in MISSIONS:
        created_directories: set[str] = set()
        for entry in mission.initial_fs:
            assert entry.path.startswith(HOME + "/"), (mission.id, entry.path)
            assert entry.type in ("file", "directory"), (mission.id, entry.path)
            parent = posixpath.dirname(entry.path)
            if parent not in ROOT_LEVEL_PARENTS:
                assert parent in created_directories, (mission.id, entry.path)
            if entry.type == "directory":
                created_directories.add(entry.path)
            else:
                assert entry.content is not None, (mission.id, entry.path)


def test_objective_paths_are_absolute_and_under_home() -> None:
    for mission in MISSIONS:
        for path in _condition_paths(mission):
            assert path.startswith(HOME + "/") or path == HOME, (mission.id, path)
            assert posixpath.normpath(path) == path, (mission.id, path)


def test_objectives_have_unique_keys_and_descriptions_per_mission() -> None:
    for mission in MISSIONS:
        keys = [objective.key for objective in mission.objectives]
        assert len(set(keys)) == len(keys), mission.id
        assert all(objective.description.strip() for objective in mission.objectives)


def test_fixed_texts_are_used_consistently() -> None:
    m07 = get_mission("m07-copias")
    m09 = get_mission("m09-limpieza")
    m11 = get_mission("m11-proyecto")
    m12 = get_mission("m12-desafio-final")
    assert m07 is not None and m09 is not None and m11 is not None and m12 is not None
    assert m07.objectives[0].conditions[0].content == m07.initial_fs[0].content
    assert m09.objectives[1].conditions[0].content == m09.initial_fs[3].content
    assert m12.objectives[0].conditions[0].content == m12.initial_fs[1].content


def test_get_mission_returns_none_for_unknown_ids() -> None:
    assert get_mission("m01-primera-terminal") is not None
    assert get_mission("m99-no-existe") is None


def test_mission_spec_rejects_a_wrong_number_of_hints() -> None:
    from dataclasses import replace

    mission = get_mission("m01-primera-terminal")
    assert mission is not None
    with pytest.raises(ValueError):
        replace(mission, hints=("solo una",))  # type: ignore[arg-type]


def test_conditions_reject_relative_paths_and_bad_parameters() -> None:
    with pytest.raises(ValueError):
        PathExists("documentos")
    with pytest.raises(ValueError):
        PathAbsent("/home/estudiante/../x")
    with pytest.raises(ValueError):
        PathExists("/home/estudiante/", "directory")
    with pytest.raises(ValueError):
        PathExists("/home/estudiante", "link")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        CommandSucceeded("curl")
    with pytest.raises(ValueError):
        CommandSucceeded("cd", arg_style="relative")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        CommandSucceeded("ls", target="documentos")
    with pytest.raises(ValueError):
        CwdIs("home")
    with pytest.raises(ValueError):
        Visited("/home//estudiante")


def test_conditions_are_immutable_and_have_closed_kinds() -> None:
    kinds = {condition_type.kind for condition_type in CONDITION_TYPES}
    assert kinds == {
        "path_exists",
        "path_absent",
        "file_content_equals",
        "cwd_is",
        "command_succeeded",
        "visited",
    }
    condition = PathExists(f"{HOME}/fotos", "directory")
    with pytest.raises(AttributeError):
        condition.path = "/otro"  # type: ignore[misc]


def test_achievements_catalog_has_the_six_contract_entries() -> None:
    assert [spec.id for spec in ACHIEVEMENTS] == [
        "primer-paso",
        "explorador",
        "organizador",
        "sin-errores",
        "constancia",
        "maestro-terminal",
    ]
    assert len({spec.position for spec in ACHIEVEMENTS}) == 6
    assert all(len(spec.title) <= 80 and len(spec.description) <= 200 for spec in ACHIEVEMENTS)
