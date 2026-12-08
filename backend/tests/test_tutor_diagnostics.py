"""Diagnostico de errores reales del laboratorio (docs/CONTRACT_PHASE5.md §7).

Las ejecuciones fallidas las produce el motor REAL del laboratorio; el tutor solo
las lee. Los textos de stderr que se comprueban son los de commands/*.py y vfs.py.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest

from app.services.lab import engine
from app.services.lab.commands import COMMAND_REGISTRY
from app.services.tutor import responses
from app.services.tutor.context import TutorContext, build_context, find_execution
from app.services.tutor.diagnostics import Diagnosis, diagnose
from app.services.tutor.interpretation import detect_unsupported
from tests.lab_support import LabShell


@pytest.fixture
def shell(make_shell) -> Iterator[LabShell]:  # type: ignore[no-untyped-def]
    lab = make_shell()
    lab.ok("mkdir proyectos", "touch notas.txt")
    yield lab


def _diagnose(shell: LabShell, command: str) -> tuple[Diagnosis, TutorContext]:
    outcome = shell.run(command)
    assert outcome.execution_id is not None
    record = find_execution(shell.db, shell.session_id, outcome.execution_id)
    assert record is not None
    ctx = build_context(shell.db, shell.session(), shell.limits, max_entries=50, history=5)
    return diagnose(record, ctx, shell.limits), ctx


def test_missing_directory_with_close_match_suggests_a_validated_cd(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cd proyecto")
    assert diagnosis.kind == "directory_not_found"
    assert diagnosis.candidates == ("proyectos",)
    assert diagnosis.command == "cd proyectos"
    assert any("Si te referías a ella" in note for note in diagnosis.notes)


def test_missing_directory_without_match_recommends_ls(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cd zzzzqqq")
    assert diagnosis.kind == "directory_not_found"
    assert diagnosis.command is None
    assert diagnosis.candidates == ()
    assert any("`ls`" in note for note in diagnosis.notes)


def test_missing_file_suggests_the_real_name_with_cat(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cat nota.txt")
    assert diagnosis.kind == "file_not_found"
    assert diagnosis.candidates == ("notas.txt",)
    assert diagnosis.command == "cat notas.txt"


def test_suggestions_are_computed_from_the_current_vfs(shell: LabShell) -> None:
    outcome = shell.run("cat nota.txt")
    assert outcome.execution_id is not None
    record = find_execution(shell.db, shell.session_id, outcome.execution_id)
    assert record is not None
    ctx = build_context(shell.db, shell.session(), shell.limits, max_entries=50, history=5)
    assert diagnose(record, ctx, shell.limits).candidates == ("notas.txt",)
    # Se borra el candidato DESPUES del error: el diagnostico ya no puede sugerirlo.
    shell.ok("rm notas.txt")
    later_ctx = build_context(shell.db, shell.session(), shell.limits, max_entries=50, history=5)
    later = diagnose(record, later_ctx, shell.limits)
    assert later.candidates == ()
    assert later.command is None


def test_rm_on_a_directory_is_reported(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "rm proyectos")
    assert diagnosis.kind == "is_a_directory"
    assert diagnosis.command is None


def test_mkdir_existing_name_is_already_exists(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "mkdir proyectos")
    assert diagnosis.kind == "already_exists"
    assert diagnosis.command is None


def test_cd_into_a_file_is_not_a_directory(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cd notas.txt")
    assert diagnosis.kind == "not_a_directory"


def test_rm_force_option_is_unsupported(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "rm -f proyectos")
    assert diagnosis.kind == "unsupported_option"
    assert diagnosis.command is None
    assert any("rm" in note for note in diagnosis.notes)


def test_rmdir_nonempty_explains_recursive_alternative(shell: LabShell) -> None:
    shell.ok("touch proyectos/nota.txt")
    diagnosis, _ = _diagnose(shell, "rmdir proyectos")
    assert "rm -r" in diagnosis.message
    assert "No hay papelera" in diagnosis.message
    assert diagnosis.command is None


def test_recursive_delete_of_current_directory_explains_navigation(shell: LabShell) -> None:
    shell.ok("cd proyectos")
    diagnosis, _ = _diagnose(shell, "rm -r .")
    assert "cd" in diagnosis.message and "pwd" in diagnosis.message
    assert diagnosis.command is None


def test_ls_option_is_unsupported_with_a_plain_alternative(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "ls -la")
    assert diagnosis.kind == "unsupported_option"
    assert any("`ls`" in note for note in diagnosis.notes)


def test_directory_suggestion_agrees_in_feminine(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cd proyecto")
    assert "Ahora mismo hay una carpeta llamada `proyectos`." in diagnosis.message
    assert "llamado" not in diagnosis.message
    assert any("Si te referías a ella," in note for note in diagnosis.notes)


def test_file_suggestion_agrees_in_masculine(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "cat nota.txt")
    assert "Ahora mismo hay un archivo llamado `notas.txt`." in diagnosis.message
    assert "llamada" not in diagnosis.message
    assert any("Si te referías a él," in note for note in diagnosis.notes)


def test_unsupported_option_usage_has_no_doubled_period(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "rm -f proyectos")
    usage = COMMAND_REGISTRY["rm"].usage
    assert usage == "rm [-r|-R] RUTA..."
    assert f"Sin esa opción, `rm` funciona así: `{usage}`" in diagnosis.notes
    assert all("...." not in note for note in diagnosis.notes)


def test_cd_dash_is_not_supported_by_the_simulator(shell: LabShell) -> None:
    # El parser acepta `cd -`, pero el simulador lo trata como una carpeta llamada "-".
    diagnosis, _ = _diagnose(shell, "cd -")
    assert diagnosis.kind == "directory_not_found"
    assert diagnosis.command is None


def test_cp_without_destination_is_missing_operand(shell: LabShell) -> None:
    assert _diagnose(shell, "cp notas.txt")[0].kind == "missing_operand"
    assert _diagnose(shell, "cp")[0].kind == "missing_operand"


def test_unclosed_quotes_are_explained(shell: LabShell) -> None:
    assert _diagnose(shell, "cd 'abierta")[0].kind == "unclosed_quotes"


def test_pipes_are_explained_as_shell_constructs(shell: LabShell) -> None:
    diagnosis = _diagnose(shell, "echo hola | cat")[0]
    assert diagnosis.kind == "shell_construct"
    assert "tuberías" in diagnosis.message


def test_unknown_command_suggests_the_closest_supported_one(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "lss")
    assert diagnosis.kind == "unknown_command"
    assert any("`ls`" in note for note in diagnosis.notes)


def test_successful_execution_has_no_error(shell: LabShell) -> None:
    assert _diagnose(shell, "pwd")[0].kind == "no_error"


def test_missing_intermediate_directory_is_reported_without_inventing_names(shell: LabShell) -> None:
    diagnosis = _diagnose(shell, "cat noexiste/x.txt")[0]
    assert diagnosis.kind == "file_not_found"
    assert diagnosis.command is None


def test_error_explanation_truncates_stderr_to_300_characters(shell: LabShell) -> None:
    diagnosis = _diagnose(shell, "cd nope")[0]
    long = Diagnosis(
        kind=diagnosis.kind, title=diagnosis.title, message=diagnosis.message,
        execution_id=diagnosis.execution_id, raw_input=diagnosis.raw_input,
        status=diagnosis.status, exit_code=diagnosis.exit_code, stderr="x" * 1000,
        command_name="cd",
    )
    response = responses.error_explanation(long, shell.limits)
    assert response.diagnosis is not None
    assert len(response.diagnosis.stderr) == 300


def test_diagnosis_never_runs_the_engine(shell: LabShell, monkeypatch: pytest.MonkeyPatch) -> None:
    diagnosis, _ = _diagnose(shell, "cd proyecto")
    calls: list[str] = []
    monkeypatch.setattr(engine, "execute", lambda *a, **k: calls.append("execute") or None)
    ctx = build_context(shell.db, shell.session(), shell.limits, max_entries=50, history=5)
    record = find_execution(shell.db, shell.session_id, diagnosis.execution_id or "")
    assert record is not None
    diagnose(record, ctx, shell.limits)
    assert calls == []


def test_mv_recursive_option_says_mv_moves_directories_without_options(shell: LabShell) -> None:
    diagnosis, _ = _diagnose(shell, "mv -r proyectos documentos")
    assert diagnosis.kind == "unsupported_option"
    assert diagnosis.command is None
    mv_note = next(note for note in diagnosis.notes if "directorios" in note and "mv" in note)
    assert "sin ninguna opción" in mv_note
    assert f"`{COMMAND_REGISTRY['mv'].examples[-1]}`" in mv_note
    assert "no se pueden borrar" not in mv_note


@pytest.mark.parametrize("command", ["cp -r proyectos copia"])
def test_rm_and_cp_recursive_notes_do_not_mention_mv(shell: LabShell, command: str) -> None:
    diagnosis, _ = _diagnose(shell, command)
    assert diagnosis.kind == "unsupported_option"
    assert any("no se pueden copiar directorios con su contenido" in note
               for note in diagnosis.notes)
    assert not any(re.search(r"\bmv\b", note) for note in diagnosis.notes)


@pytest.mark.parametrize("command", ["cp -r proyectos copia", "mv -r proyectos documentos"])
def test_no_tutor_text_denies_moving_directories(shell: LabShell, command: str) -> None:
    diagnosis, _ = _diagnose(shell, command)
    texts = [diagnosis.title, diagnosis.message, *diagnosis.notes, *diagnosis.warnings]
    assert not any("mover directorios con su contenido" in text for text in texts)


def test_interpretation_hint_for_mv_recursive_option_matches_diagnostics() -> None:
    finding = detect_unsupported("quiero usar mv -r proyectos documentos")
    assert finding is not None and finding.command == "mv"
    assert finding.hint is not None
    assert "mv" in finding.hint and "sin ninguna opción" in finding.hint
    assert "mover directorios con su contenido" not in finding.hint
