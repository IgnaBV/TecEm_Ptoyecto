"""Validacion sintactica y contextual del tutor (docs/CONTRACT_PHASE5.md §6). Usa el VFS real."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

import pytest

from app.services.lab.limits import LabLimits
from app.services.tutor.context import TutorContext, build_context
from app.services.tutor.validation import NO_TRASH_WARNING, check_syntax, valid_example, validate_recommendation
from tests.lab_support import LabShell


def _context(shell: LabShell) -> TutorContext:
    return build_context(shell.db, shell.session(), shell.limits, max_entries=50, history=5)


@pytest.fixture
def shell(make_shell) -> Iterator[LabShell]:  # type: ignore[no-untyped-def]
    lab = make_shell()
    lab.ok("mkdir proyectos", "touch notas.txt", 'touch "mi nota.txt"')
    yield lab


@pytest.fixture
def ctx(shell: LabShell) -> TutorContext:
    return _context(shell)


# ---------------------------------------------------------------------------
# §6.1 Sintactica
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "command",
    ["mkdir proyectos", "mkdir 'Mis Fotos'", "ls", "cd ..", "pwd", "rm notas.txt", "cp a.txt b.txt"],
)
def test_syntax_accepts_simulator_commands(command: str) -> None:
    assert check_syntax(command, LabLimits())


@pytest.mark.parametrize(
    "command",
    [
        "mkdir -p x", "ls -la", "rm -f proyectos", "rm *.txt", "echo hola | cat",
        "touch a\nb", "cat \x1b[31mx", "lss", "", "cd 'abierta",
    ],
)
def test_syntax_rejects_options_shell_constructs_and_control_chars(command: str) -> None:
    assert not check_syntax(command, LabLimits())


def test_syntax_respects_the_command_length_limit() -> None:
    assert not check_syntax("mkdir " + "a" * 20, LabLimits(max_command_length=10))


def test_expected_arguments_must_match_exactly() -> None:
    assert check_syntax("cp a.txt b.txt", LabLimits(), expected=["cp", "a.txt", "b.txt"])
    assert not check_syntax("cp a.txt b.txt", LabLimits(), expected=["cp", "a.txt"])


def test_examples_must_pass_the_parser() -> None:
    assert valid_example("mkdir proyectos", LabLimits())
    assert not valid_example("ls -la", LabLimits())
    assert not valid_example(None, LabLimits())


# ---------------------------------------------------------------------------
# §6.2 Contextual: creacion
# ---------------------------------------------------------------------------
def test_create_new_name_is_recommended(ctx: TutorContext) -> None:
    result = validate_recommendation("crear_directorio", ["nuevo"], ctx, LabLimits())
    assert result.ok and result.command == "mkdir nuevo"


def test_create_existing_name_is_refused(ctx: TutorContext) -> None:
    result = validate_recommendation("crear_directorio", ["proyectos"], ctx, LabLimits())
    assert not result.ok and result.reason == "already_exists"
    assert result.command is None
    assert "proyectos" in result.message


def test_create_existing_file_name_is_refused_for_touch(ctx: TutorContext) -> None:
    result = validate_recommendation("crear_archivo", ["notas.txt"], ctx, LabLimits())
    assert result.reason == "already_exists"


def test_create_inside_missing_parent_is_refused(ctx: TutorContext) -> None:
    result = validate_recommendation("crear_directorio", ["noexiste/x"], ctx, LabLimits())
    assert result.reason == "not_found"


def test_create_with_spaces_is_quoted(ctx: TutorContext) -> None:
    result = validate_recommendation("crear_directorio", ["Mis Fotos"], ctx, LabLimits())
    assert result.ok and result.command == "mkdir 'Mis Fotos'"


# ---------------------------------------------------------------------------
# §6.2 Contextual: navegacion y lectura
# ---------------------------------------------------------------------------
def test_cd_existing_directory_and_up(ctx: TutorContext) -> None:
    assert validate_recommendation("cambiar_directorio", ["documentos"], ctx, LabLimits()).command == "cd documentos"
    assert validate_recommendation("cambiar_directorio", [".."], ctx, LabLimits()).command == "cd .."
    assert validate_recommendation("cambiar_directorio", [], ctx, LabLimits()).command == "cd"


def test_cd_to_file_is_refused_with_cat_hint(ctx: TutorContext) -> None:
    result = validate_recommendation("cambiar_directorio", ["notas.txt"], ctx, LabLimits())
    assert result.reason == "not_a_directory"
    assert result.command is None
    assert any("cat notas.txt" in note for note in result.notes)


def test_cd_missing_directory_suggests_real_name_without_command(ctx: TutorContext) -> None:
    result = validate_recommendation("cambiar_directorio", ["documento"], ctx, LabLimits())
    assert result.reason == "not_found"
    assert result.command is None
    assert result.candidates == ("documentos",)


def test_cd_matches_names_ignoring_case_as_candidates(ctx: TutorContext) -> None:
    result = validate_recommendation("cambiar_directorio", ["Documentos"], ctx, LabLimits())
    assert result.reason == "not_found"
    assert "documentos" in result.candidates


def test_listar_with_a_file_is_refused(ctx: TutorContext) -> None:
    result = validate_recommendation("listar_archivos", ["notas.txt"], ctx, LabLimits())
    assert result.reason == "not_a_directory"


def test_read_existing_file_and_refuse_directory(ctx: TutorContext) -> None:
    assert validate_recommendation("leer_archivo", ["readme.txt"], ctx, LabLimits()).command == "cat readme.txt"
    result = validate_recommendation("leer_archivo", ["documentos"], ctx, LabLimits())
    assert result.reason == "is_a_directory"


def test_read_missing_file_is_not_found(ctx: TutorContext) -> None:
    result = validate_recommendation("leer_archivo", ["nada.txt"], ctx, LabLimits())
    assert result.reason == "not_found" and result.command is None


def test_no_argument_intents_return_their_command(ctx: TutorContext) -> None:
    assert validate_recommendation("consultar_ubicacion", [], ctx, LabLimits()).command == "pwd"
    assert validate_recommendation("limpiar_terminal", [], ctx, LabLimits()).command == "clear"
    assert validate_recommendation("listar_archivos", [], ctx, LabLimits()).command == "ls"


# ---------------------------------------------------------------------------
# §6.2 y §6.3 Seguridad: borrado, copia y movimiento
# ---------------------------------------------------------------------------
def test_delete_existing_file_carries_no_trash_warning(ctx: TutorContext) -> None:
    result = validate_recommendation("eliminar_archivo", ["notas.txt"], ctx, LabLimits())
    assert result.ok and result.command == "rm notas.txt"
    assert NO_TRASH_WARNING in result.warnings


def test_delete_directory_gives_no_command_and_explains_rm_r(ctx: TutorContext) -> None:
    result = validate_recommendation("eliminar_archivo", ["proyectos"], ctx, LabLimits())
    assert result.reason == "directory_delete"
    assert result.command is None
    assert "rm -r" in result.message
    assert NO_TRASH_WARNING in result.warnings


def test_copy_missing_source_is_not_found(ctx: TutorContext) -> None:
    result = validate_recommendation("copiar_archivo", ["nada.txt", "copia.txt"], ctx, LabLimits())
    assert result.reason == "not_found" and result.command is None


def test_copy_directory_is_refused_because_cp_r_is_missing(ctx: TutorContext) -> None:
    result = validate_recommendation("copiar_archivo", ["proyectos", "copia"], ctx, LabLimits())
    assert result.reason == "is_a_directory"
    assert "cp -r" in result.message


def test_copy_to_new_name_is_recommended(ctx: TutorContext) -> None:
    result = validate_recommendation("copiar_archivo", ["notas.txt", "respaldo.txt"], ctx, LabLimits())
    assert result.ok and result.command == "cp notas.txt respaldo.txt"


def test_copy_over_existing_file_is_not_recommended(ctx: TutorContext) -> None:
    result = validate_recommendation("copiar_archivo", ["notas.txt", "mi nota.txt"], ctx, LabLimits())
    assert result.reason == "overwrite"
    assert result.command is None
    assert result.warnings


def test_copy_into_existing_directory_is_valid(ctx: TutorContext) -> None:
    result = validate_recommendation("copiar_archivo", ["notas.txt", "proyectos"], ctx, LabLimits())
    assert result.ok and result.command == "cp notas.txt proyectos"


def test_move_directory_into_existing_directory_is_valid(ctx: TutorContext) -> None:
    result = validate_recommendation("mover_archivo", ["proyectos", "documentos"], ctx, LabLimits())
    assert result.ok and result.command == "mv proyectos documentos"


def test_move_rename_to_new_name(ctx: TutorContext) -> None:
    result = validate_recommendation("mover_archivo", ["notas.txt", "tareas.txt"], ctx, LabLimits())
    assert result.ok and result.command == "mv notas.txt tareas.txt"


def test_names_are_never_invented_when_a_parent_is_missing(ctx: TutorContext) -> None:
    result = validate_recommendation("mover_archivo", ["notas.txt", "no/existe/x.txt"], ctx, LabLimits())
    assert result.command is None
    assert result.reason == "not_found"


def test_limits_are_not_bypassed_by_small_max_length(shell: LabShell) -> None:
    limits = replace(shell.limits, max_command_length=12)
    ctx = build_context(shell.db, shell.session(), limits, max_entries=50, history=5)
    result = validate_recommendation("crear_directorio", ["unnombrelargo"], ctx, limits)
    assert result.reason == "invalid_syntax"


def test_move_existing_directory_into_existing_directory_recommends_a_real_command(shell: LabShell) -> None:
    shell.ok("mkdir carpeta_destino")
    result = validate_recommendation("mover_archivo", ["proyectos", "carpeta_destino"], _context(shell), LabLimits())
    assert result.ok and result.command == "mv proyectos carpeta_destino"
    shell.ok(result.command)  # el simulador lo acepta tal cual
    assert shell.out("ls carpeta_destino").split() == ["proyectos/"]


def test_move_directory_into_itself_is_refused_even_when_target_is_new(ctx: TutorContext) -> None:
    result = validate_recommendation("mover_archivo", ["proyectos", "proyectos/sub"], ctx, LabLimits())
    assert result.command is None
    assert result.reason == "into_itself"


def test_move_directory_over_existing_file_is_refused(ctx: TutorContext) -> None:
    result = validate_recommendation("mover_archivo", ["proyectos", "notas.txt"], ctx, LabLimits())
    assert result.command is None
    assert result.reason == "invalid_operation"


def test_move_directory_onto_existing_same_name_directory_is_refused(shell: LabShell) -> None:
    shell.ok("mkdir carpeta_destino", "mkdir carpeta_destino/proyectos")
    result = validate_recommendation("mover_archivo", ["proyectos", "carpeta_destino"], _context(shell), LabLimits())
    assert result.command is None
    assert result.reason == "invalid_operation"


def test_move_title_covers_directories() -> None:
    from app.services.tutor.responses import INTENT_TITLES

    assert INTENT_TITLES["mover_archivo"] == "Mover o renombrar un archivo o directorio"
