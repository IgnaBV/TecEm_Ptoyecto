"""Motor del laboratorio: los 12 comandos, estados, exit codes y mensajes."""

from __future__ import annotations

import pytest

from app.services.lab.commands import COMMAND_REGISTRY
from app.services.lab.initial_content import README_TXT
from tests.lab_support import LabShell

HOME_LS = "descargas/\ndocumentos/\nreadme.txt"


def test_registry_has_the_12_commands() -> None:
    assert list(COMMAND_REGISTRY) == [
        "mkdir", "touch", "ls", "cd", "pwd", "rm", "rmdir", "cp", "mv", "cat", "clear", "help",
    ]


# ---------------------------------------------------------------------------
# Casos correctos
# ---------------------------------------------------------------------------
def test_pwd_and_cd(shell: LabShell) -> None:
    assert shell.out("pwd") == "/home/estudiante"
    r = shell.run("cd documentos")
    assert (r.status, r.exit_code, r.stdout, r.stderr) == ("success", 0, "", "")
    assert (r.previous_directory, r.current_directory, r.prompt_path) == (
        "/home/estudiante", "/home/estudiante/documentos", "~/documentos",
    )
    assert r.filesystem_changed is False
    assert shell.run("cd ..").current_directory == "/home/estudiante"
    assert shell.run("cd /").prompt_path == "/"
    assert shell.run("cd ..").current_directory == "/"  # .. en / se queda en /
    assert shell.run("cd").current_directory == "/home/estudiante"
    shell.ok("cd /home")
    assert shell.run("cd ~").prompt_path == "~"
    assert shell.run("cd ~/descargas").current_directory == "/home/estudiante/descargas"
    assert shell.run("cd /home").prompt_path == "/home"


def test_ls_variants(shell: LabShell) -> None:
    assert shell.out("ls") == HOME_LS
    assert shell.out("ls documentos") == "bienvenida.txt"
    assert shell.out("ls descargas") == ""
    assert shell.out("ls readme.txt") == "readme.txt"
    assert shell.out("ls /") == "home/"
    assert shell.out("ls ~ /home") == f"/home:\nestudiante/\n\n~:\n{HOME_LS}"
    assert shell.out("ls documentos readme.txt descargas") == (
        "readme.txt\n\ndescargas:\n\ndocumentos:\nbienvenida.txt"
    )
    r = shell.run("ls noexiste documentos")
    assert (r.status, r.exit_code) == ("invalid_operation", 1)
    assert r.stdout == "documentos:\nbienvenida.txt"
    assert r.stderr == "ls: no se puede acceder a 'noexiste': No existe el archivo o el directorio"


def test_ls_sorted_by_code_point(shell: LabShell) -> None:
    shell.ok("mkdir zeta", "touch Alfa beta _x 10.txt 9.txt")
    assert shell.out("ls") == "10.txt\n9.txt\nAlfa\n_x\nbeta\ndescargas/\ndocumentos/\nreadme.txt\nzeta/"


def test_mkdir_and_touch(shell: LabShell) -> None:
    r = shell.run("mkdir proyectos fotos")
    assert (r.status, r.stdout, r.filesystem_changed) == ("success", "", True)
    shell.ok("mkdir proyectos/web", "touch proyectos/web/index.html notas.txt")
    assert shell.out("ls proyectos/web") == "index.html"
    node = shell.node("~/notas.txt")
    assert node is not None and node.content == "" and node.size == 0


def test_touch_existing_updates_date_only(shell: LabShell) -> None:
    before = shell.node("~/readme.txt")
    assert before is not None
    content, modified = before.content, before.modified_at
    r = shell.run("touch readme.txt documentos")
    assert r.exit_code == 0 and r.filesystem_changed is True
    after = shell.node("~/readme.txt")
    assert after is not None and after.content == content and after.modified_at >= modified


def test_names_with_spaces(shell: LabShell) -> None:
    shell.ok('touch "mi archivo.txt"', "mkdir 'mis cosas'")
    assert shell.out("ls") == "descargas/\ndocumentos/\nmi archivo.txt\nmis cosas/\nreadme.txt"
    shell.ok('mv "mi archivo.txt" "mis cosas"', 'cd "mis cosas"')
    assert shell.out("ls") == "mi archivo.txt"
    assert shell.out("pwd") == "/home/estudiante/mis cosas"


def test_cat(shell: LabShell) -> None:
    assert shell.out("cat readme.txt") == README_TXT.removesuffix("\n")
    two = shell.out("cat readme.txt documentos/bienvenida.txt")
    assert two.startswith("Bienvenido") and two.endswith("laboratorio.")
    r = shell.run("cat documentos")
    assert (r.status, r.exit_code, r.stderr) == ("invalid_operation", 1, "cat: documentos: Es un directorio")
    r = shell.run("cat nada.txt readme.txt")
    assert r.exit_code == 1 and r.stdout.startswith("Bienvenido")
    assert r.stderr == "cat: nada.txt: No existe el archivo o el directorio"
    shell.ok("touch vacio.txt")
    assert shell.out("cat vacio.txt") == ""


def test_cp_errors(shell: LabShell) -> None:
    r = shell.run("cp documentos copia")
    assert r.stderr == "cp: -r no especificado; se omite el directorio 'documentos'"
    assert r.exit_code == 1
    r = shell.run("cp nada.txt x")
    assert r.stderr == "cp: no se puede acceder a 'nada.txt': No existe el archivo o el directorio"
    r = shell.run("cp readme.txt nada/x.txt")
    assert r.stderr.endswith("No existe el archivo o el directorio") and r.exit_code == 1
    r = shell.run("cp readme.txt readme.txt")
    assert r.stderr == "cp: 'readme.txt' y 'readme.txt' son el mismo archivo"
    shell.ok("mkdir d", "mkdir d/readme.txt")
    r = shell.run("cp readme.txt d")
    assert r.stderr == "cp: no se puede sobrescribir el directorio 'd/readme.txt' con un no directorio"


def test_mv_errors(shell: LabShell) -> None:
    r = shell.run("mv nada.txt x")
    assert r.stderr == "mv: no se puede mover 'nada.txt': No existe el archivo o el directorio"
    r = shell.run("mv readme.txt nada/x")
    assert r.exit_code == 1 and "No existe el archivo o el directorio" in r.stderr
    shell.ok("mkdir d", "mkdir d/readme.txt", "mkdir e", "mkdir e/sub", "mkdir f")
    r = shell.run("mv readme.txt d")
    assert r.stderr == "mv: no se puede sobrescribir el directorio 'd/readme.txt' con un no directorio"
    r = shell.run("mv f readme.txt")
    assert r.stderr == "mv: no se puede sobrescribir el no directorio 'readme.txt' con el directorio 'f'"
    shell.ok("mkdir sub")
    r = shell.run("mv sub e")
    assert r.exit_code == 1 and "El archivo ya existe" in r.stderr
    r = shell.run("mv readme.txt ./readme.txt")
    assert r.stderr == "mv: 'readme.txt' y './readme.txt' son el mismo archivo"
    assert shell.node("~/readme.txt") is not None


def test_rm_multiple_operands_partial_failure(shell: LabShell) -> None:
    shell.ok("touch a b")
    r = shell.run("rm a nada b")
    assert (r.status, r.exit_code, r.filesystem_changed) == ("invalid_operation", 1, True)
    assert r.stderr == "rm: no se puede borrar 'nada': No existe el archivo o el directorio"
    assert shell.node("~/a") is None and shell.node("~/b") is None


def test_clear(shell: LabShell) -> None:
    r = shell.run("clear")
    assert (r.status, r.stdout, r.clear_terminal, r.filesystem_changed) == ("success", "", True, False)
    assert r.execution_id is not None


def test_help(shell: LabShell) -> None:
    out = shell.out("help")
    lines = out.split("\n")
    assert lines[0] == "Comandos disponibles en el simulador de RootQuest:"
    assert len(lines) == 14
    assert lines[1] == "  mkdir   Crea directorios"
    assert lines[-1] == "Escribe «help COMANDO» para ver la ayuda detallada de un comando."
    detail = shell.out("help cp")
    assert detail.startswith("cp: Copia archivos\nUso: cp ORIGEN DESTINO\nEjemplos:\n  cp notas.txt copia.txt")
    r = shell.run("help sudo")
    assert (r.status, r.exit_code, r.stderr) == ("invalid_operation", 1, "help: no hay ayuda para «sudo»")


# ---------------------------------------------------------------------------
# Errores
# ---------------------------------------------------------------------------
def test_unknown_command(shell: LabShell) -> None:
    r = shell.run("sudo apt install x")
    assert (r.status, r.exit_code, r.parsed_name) == ("unknown_command", 127, None)
    assert r.stderr == "sudo: orden no encontrada. Escribe help para ver los comandos disponibles."
    assert r.execution_id is not None  # se registra en el historial


@pytest.mark.parametrize(
    ("command", "stderr_start"),
    [
        ("mkdir", "mkdir: falta un operando"),
        ("touch", "touch: falta un operando de archivo"),
        ("rm", "rm: falta un operando"),
        ("cat", "cat: falta un operando de archivo"),
        ("cp", "cp: falta un operando de archivo"),
        ("cp a", "cp: falta el archivo de destino después de 'a'"),
        ("mv a", "mv: falta el archivo de destino después de 'a'"),
        ("cp a b c", "cp: demasiados argumentos"),
        ("mv a b c", "mv: demasiados argumentos"),
        ("cd a b", "cd: demasiados argumentos"),
        ("pwd x", "pwd: demasiados argumentos"),
        ("clear x", "clear: demasiados argumentos"),
        ("help a b", "help: demasiados argumentos"),
    ],
)
def test_usage_errors(shell: LabShell, command: str, stderr_start: str) -> None:
    r = shell.run(command)
    assert (r.status, r.exit_code, r.success) == ("syntax_error", 2, False)
    assert r.stderr.startswith(stderr_start)
    assert r.parsed_name == command.split()[0]


@pytest.mark.parametrize(
    ("command", "stderr"),
    [
        ("cd nada", "cd: nada: No existe el archivo o el directorio"),
        ("cd readme.txt", "cd: readme.txt: No es un directorio"),
        ("cd readme.txt/x", "cd: readme.txt/x: No es un directorio"),
        ("rm nada.txt", "rm: no se puede borrar 'nada.txt': No existe el archivo o el directorio"),
        ("mkdir documentos", "mkdir: no se puede crear el directorio 'documentos': El archivo ya existe"),
        ("mkdir a/b", "mkdir: no se puede crear el directorio 'a/b': No existe el archivo o el directorio"),
        ("touch nada/x.txt", "touch: no se puede efectuar 'touch' sobre 'nada/x.txt': No existe el archivo o el directorio"),
        ("touch readme.txt/x", "touch: no se puede efectuar 'touch' sobre 'readme.txt/x': No es un directorio"),
        ("mkdir " + "x" * 256, "mkdir: no se puede crear el directorio '" + "x" * 256 + "': Nombre de archivo demasiado largo"),
    ],
)
def test_invalid_operations(shell: LabShell, command: str, stderr: str) -> None:
    r = shell.run(command)
    assert (r.status, r.exit_code) == ("invalid_operation", 1)
    assert r.stderr == stderr
    assert r.filesystem_changed is False


@pytest.mark.parametrize(
    ("command", "option"), [("ls -l", "-l"), ("rm -f documentos", "-f"), ("mkdir -p a/b", "-p"), ("cd -", None)]
)
def test_unsupported_options(shell: LabShell, command: str, option: str | None) -> None:
    r = shell.run(command)
    if option is None:  # "-" solo no es una opcion: cd intenta entrar en "-"
        assert r.status == "invalid_operation"
        return
    name = command.split()[0]
    assert (r.status, r.exit_code) == ("unsupported", 2)
    assert r.stderr == f"{name}: la opción «{option}» todavía no está disponible en el simulador"
    assert r.parsed_name == name
    assert shell.node("~/a") is None and shell.node("~/documentos") is not None


@pytest.mark.parametrize(
    "command", ["ls | wc", "ls > a.txt", "ls; rm readme.txt", "mkdir a && cd a", "cat $(ls)",
                "cat `ls`", "cd $HOME", "rm *", "rm readme.tx?", "rm [r]eadme.txt", "ls &"],
)
def test_shell_constructs_do_nothing(shell: LabShell, command: str) -> None:
    r = shell.run(command)
    assert (r.status, r.exit_code, r.parsed_name) == ("syntax_error", 2, None)
    assert "todavía no" in r.stderr and "simulador de RootQuest" in r.stderr
    assert shell.node("~/readme.txt") is not None and shell.node("~/a") is None
    assert shell.node("~/a.txt") is None


@pytest.mark.parametrize("command", ['touch "abc', "cat 'readme.txt"])
def test_unclosed_quotes(shell: LabShell, command: str) -> None:
    r = shell.run(command)
    assert (r.status, r.exit_code, r.stderr) == ("syntax_error", 2, "error de sintaxis: comillas sin cerrar")


@pytest.mark.parametrize("command", ["ls\x1b[2J", "touch a\x00b", "ls\x07", "pwd\rrm readme.txt"])
def test_control_characters(shell: LabShell, command: str) -> None:
    r = shell.run(command)
    assert (r.status, r.exit_code) == ("syntax_error", 2)
    assert "caracteres de control" in r.stderr
    assert shell.node("~/readme.txt") is not None


def test_empty_input_not_recorded(shell: LabShell) -> None:
    r = shell.run("   ")
    assert (r.status, r.exit_code, r.execution_id, r.parsed_name) == ("empty", 0, None, None)
    assert shell.session().history_seq == 0


def test_command_too_long(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_command_length=20)
    r = shell.run("touch " + "a" * 30)
    assert (r.status, r.exit_code) == ("syntax_error", 2)
    assert "20 caracteres" in r.stderr


def test_too_many_args(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_args=3)
    r = shell.run("touch a b c d")
    assert (r.status, r.exit_code) == ("syntax_error", 2)
    assert shell.node("~/a") is None


def test_filesystem_changed_flags(shell: LabShell) -> None:
    flags = {
        cmd: shell.run(cmd).filesystem_changed
        for cmd in ["ls", "pwd", "cd documentos", "cd ..", "cat readme.txt", "mkdir x",
                    "touch y", "touch y", "cp y z", "mv z w", "rm w", "clear", "help", "rm nada"]
    }
    assert flags == {
        "ls": False, "pwd": False, "cd documentos": False, "cd ..": False, "cat readme.txt": False,
        "mkdir x": True, "touch y": True, "cp y z": True, "mv z w": True, "rm w": True,
        "clear": False, "help": False, "rm nada": False,
    }


def test_execution_record_is_structured(shell: LabShell) -> None:
    from app.models.lab import LabCommandExecution

    r = shell.run("cd documentos")
    record = shell.db.get(LabCommandExecution, r.execution_id)
    assert record is not None
    assert (record.raw_input, record.command, record.args) == ("cd documentos", "cd", ["documentos"])
    assert (record.cwd_before, record.cwd_after) == ("/home/estudiante", "/home/estudiante/documentos")
    assert record.duration_ms >= 0 and record.seq == 1


def test_failed_transaction_rolls_back(shell: LabShell, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.lab import history_service

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(history_service, "record_execution", boom)
    with pytest.raises(RuntimeError):
        shell.run("mkdir nuevo")
    monkeypatch.undo()
    assert shell.node("~/nuevo") is None  # el mkdir no quedo a medias
    assert shell.session().history_seq == 0
