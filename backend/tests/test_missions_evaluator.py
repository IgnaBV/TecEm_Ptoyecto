"""Evaluador de misiones (docs/CONTRACT_PHASE6.md §3.1): condiciones, soluciones y rutas.

Todo es lectura: los comandos se ejecutan con el motor real sobre un entorno de mision y
el evaluador solo observa el resultado.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.services.missions.catalog import MISSIONS, get_mission
from app.services.missions.conditions import (
    CommandSucceeded,
    CwdIs,
    FileContentEquals,
    PathAbsent,
    PathExists,
    Visited,
)
from app.services.missions.evaluator import (
    evaluate_condition,
    evaluate_objectives,
)
from app.services.missions.paths import resolve
from tests.missions_support import ALL_MISSION_IDS, SOLUTIONS, MissionShell


@pytest.fixture
def shell_for() -> Iterator[object]:
    shells: list[MissionShell] = []

    def factory(mission_id: str) -> MissionShell:
        shell = MissionShell(mission_id)
        shells.append(shell)
        return shell

    yield factory
    for shell in shells:
        shell.close()


def _completed(shell: MissionShell) -> dict[str, bool]:
    results = evaluate_objectives(shell.spec, shell.snapshot())
    return {item.key: item.completed for item in results}


def _all_done(shell: MissionShell) -> bool:
    return all(_completed(shell).values())


# ---------------------------------------------------------------------------
# Resolucion de rutas (pura)
# ---------------------------------------------------------------------------
HOME = "/home/estudiante"


@pytest.mark.parametrize(
    ("cwd", "operand", "expected"),
    [
        (HOME, "documentos", "/home/estudiante/documentos"),
        (HOME, "./documentos/", "/home/estudiante/documentos"),
        (f"{HOME}/documentos", "..", HOME),
        (f"{HOME}/documentos", "../descargas/x", "/home/estudiante/descargas/x"),
        (HOME, "/home/estudiante/proyectos", "/home/estudiante/proyectos"),
        (f"{HOME}/documentos", "/", "/"),
        (f"{HOME}/documentos", ".", f"{HOME}/documentos"),
        (f"{HOME}/documentos", "~", HOME),
        (f"{HOME}/documentos", "~/proyectos/2026", "/home/estudiante/proyectos/2026"),
        ("/", "..", "/"),
        ("/", "../../etc", "/etc"),
        (HOME, "/../../..", "/"),
        (HOME, "//home//estudiante/", HOME),
    ],
)
def test_resolve_handles_relative_absolute_home_and_dotdot(cwd: str, operand: str, expected: str) -> None:
    assert resolve(cwd, operand) == expected


def test_resolve_never_climbs_above_root() -> None:
    assert resolve("/home", "../../../../x") == "/x"


def test_resolve_uses_custom_home_for_tilde() -> None:
    assert resolve("/", "~/a", home="/home/otro") == "/home/otro/a"


# ---------------------------------------------------------------------------
# Entorno inicial (builder)
# ---------------------------------------------------------------------------
def test_initial_environment_has_home_cwd_and_catalog_files(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m04-lectura")
    snap = shell.snapshot()
    assert snap.cwd == HOME
    assert evaluate_condition(PathExists(HOME, "directory"), snap)
    assert evaluate_condition(PathExists(f"{HOME}/pista.txt", "file"), snap)
    assert evaluate_condition(PathExists("/home", "directory"), snap)
    assert snap.executions == ()


def test_catalog_has_twelve_missions_with_unique_positions() -> None:
    assert len(MISSIONS) == 12
    assert sorted(spec.position for spec in MISSIONS) == list(range(1, 13))
    assert get_mission("m99-no-existe") is None


# ---------------------------------------------------------------------------
# Soluciones del catalogo: cada mision se resuelve con una solucion razonable
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("mission_id", ALL_MISSION_IDS)
def test_reference_solution_completes_every_objective(shell_for, mission_id: str) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for(mission_id)
    shell.play(*SOLUTIONS[mission_id])
    assert _all_done(shell), _completed(shell)


def test_m06_both_solutions_complete_the_mission(shell_for) -> None:  # type: ignore[no-untyped-def]
    first = shell_for("m06-primeros-archivos")
    first.play("mkdir proyectos", "cd proyectos", "touch notas.txt")
    assert _all_done(first)

    second = shell_for("m06-primeros-archivos")
    second.play("mkdir proyectos", "touch proyectos/notas.txt")
    assert _all_done(second)


def test_m02_is_completed_by_ls_with_operand_and_by_cd_then_ls(shell_for) -> None:  # type: ignore[no-untyped-def]
    with_operands = shell_for("m02-explorador")
    with_operands.play("ls", "ls documentos")
    assert _all_done(with_operands)

    with_cd = shell_for("m02-explorador")
    with_cd.play("cd documentos", "ls")
    done = _completed(with_cd)
    assert done == {"listar-home": False, "listar-documentos": True}


def test_m10_accepts_absolute_and_parent_arguments(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m10-navegacion-avanzada")
    shell.play("cd /home/estudiante/proyectos/2026/redes", "cd ..", "cd /home/estudiante/documentos")
    assert _all_done(shell)


def test_m10_parent_arguments_alone_are_not_enough_without_absolute(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m10-navegacion-avanzada")
    shell.play("cd proyectos", "cd 2026", "cd redes", "cd ..", "cd ..", "cd ..", "cd documentos")
    done = _completed(shell)
    assert done["ruta-absoluta"] is False
    assert done["subir-nivel"] is True


# ---------------------------------------------------------------------------
# Condiciones: casos negativos y casos limite
# ---------------------------------------------------------------------------
def test_failed_commands_do_not_satisfy_command_or_visit_conditions(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m03-navegacion")
    shell.run("cd noexiste")  # fallo: no cuenta como visita
    shell.run("cd documentos/noexiste")
    done = _completed(shell)
    assert done == {"entrar-trabajos": False, "volver-home": False}


def test_visited_requires_a_successful_move_into_the_directory(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m03-navegacion")
    shell.play("cd documentos/trabajos", "cd ..")
    done = _completed(shell)
    assert done["entrar-trabajos"] is True
    assert done["volver-home"] is False


def test_target_must_match_the_resolved_operand(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m04-lectura")
    shell.play("cat documentos/mensaje.txt")  # no es pista.txt en el home
    done = _completed(shell)
    assert done["leer-pista"] is False
    assert done["leer-mensaje"] is True


def test_path_exists_checks_the_node_type(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m05-construye")
    shell.play("touch fotos")  # un archivo donde debe haber un directorio
    snap = shell.snapshot()
    assert evaluate_condition(PathExists(f"{HOME}/fotos", "file"), snap)
    assert not evaluate_condition(PathExists(f"{HOME}/fotos", "directory"), snap)
    assert evaluate_condition(PathExists(f"{HOME}/fotos", None), snap)


def test_path_absent_and_file_content_equals(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m08-organizacion")
    snap = shell.snapshot()
    assert evaluate_condition(PathExists(f"{HOME}/borrador.txt", "file"), snap)
    assert evaluate_condition(PathAbsent(f"{HOME}/final.txt"), snap) is True
    assert evaluate_condition(
        FileContentEquals(f"{HOME}/borrador.txt", "Borrador inicial del documento.\n"), snap
    )
    assert not evaluate_condition(FileContentEquals(f"{HOME}/borrador.txt", "otra cosa"), snap)
    assert not evaluate_condition(FileContentEquals(f"{HOME}/no-existe.txt", ""), snap)


def test_cwd_is_and_visited_are_separate_conditions(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m01-primera-terminal")
    snap = shell.snapshot()
    assert evaluate_condition(CwdIs(HOME), snap)
    assert not evaluate_condition(Visited(HOME), snap)  # sin historial no hay visitas
    assert not evaluate_condition(CommandSucceeded("pwd"), snap)


def test_command_succeeded_with_arg_style_absolute_needs_an_absolute_operand(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m10-navegacion-avanzada")
    shell.play("cd proyectos")
    snap = shell.snapshot()
    assert not evaluate_condition(CommandSucceeded("cd", arg_style="absolute"), snap)
    assert evaluate_condition(CommandSucceeded("cd"), snap)


def test_objectives_are_only_completed_when_all_conditions_hold(shell_for) -> None:  # type: ignore[no-untyped-def]
    shell = shell_for("m12-desafio-final")
    shell.play("mv descargas/reporte.txt documentos", "mkdir respaldo", "cp documentos/reporte.txt respaldo")
    done = _completed(shell)
    assert done["reporte"] is True
    assert done["respaldo"] is True
    assert done["imagenes"] is False
    assert done["limpieza"] is False
    # El cwd inicial ya es el home: "terminar en home" solo se pierde si se mueve de sitio.
    assert done["terminar-home"] is True
