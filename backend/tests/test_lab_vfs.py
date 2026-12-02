"""Sistema de archivos virtual: rutas, operaciones, limites, aislamiento y persistencia."""

from __future__ import annotations

import pytest

from app.database import session as db_session
from app.models.lab import LabNode
from app.services.lab.vfs import VfsError, VfsErrorKind, VirtualFileSystem
from tests.lab_support import LabShell

INITIAL_PATHS = {
    "/",
    "/home",
    "/home/estudiante",
    "/home/estudiante/documentos",
    "/home/estudiante/documentos/bienvenida.txt",
    "/home/estudiante/descargas",
    "/home/estudiante/readme.txt",
}


def all_paths(shell: LabShell) -> set[str]:
    vfs = shell.vfs()
    return {vfs.path_of(node) for node in vfs.iter_subtree(vfs.root)}


# ---------------------------------------------------------------------------
# Entorno inicial
# ---------------------------------------------------------------------------
def test_initial_environment(shell: LabShell) -> None:
    assert all_paths(shell) == INITIAL_PATHS
    vfs = shell.vfs()
    assert vfs.node_count() == 6
    assert shell.cwd() == "/home/estudiante"
    readme = vfs.resolve("/home/estudiante/readme.txt", vfs.root)
    assert "simulada" in (readme.content or "").lower()
    assert "ls" in (readme.content or "") and "cd documentos" in (readme.content or "")
    assert readme.size == len((readme.content or "").encode("utf-8"))
    welcome = vfs.resolve("~/documentos/bienvenida.txt", vfs.root)
    assert welcome.is_file and welcome.content


# ---------------------------------------------------------------------------
# Resolucion de rutas
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".", "/home/estudiante"),
        ("..", "/home"),
        ("../..", "/"),
        ("../../..", "/"),
        ("/..", "/"),
        ("/", "/"),
        ("~", "/home/estudiante"),
        ("~/documentos", "/home/estudiante/documentos"),
        ("documentos/", "/home/estudiante/documentos"),
        ("./documentos/../descargas", "/home/estudiante/descargas"),
        ("//home///estudiante//", "/home/estudiante"),
        ("/home/estudiante/documentos/bienvenida.txt", "/home/estudiante/documentos/bienvenida.txt"),
        ("documentos/./bienvenida.txt", "/home/estudiante/documentos/bienvenida.txt"),
    ],
)
def test_resolve_paths(shell: LabShell, path: str, expected: str) -> None:
    vfs = shell.vfs()
    cwd = vfs.home
    assert vfs.path_of(vfs.resolve(path, cwd)) == expected


def test_tilde_only_at_start(shell: LabShell) -> None:
    assert shell.run("mkdir '~'").exit_code == 1  # "~" es el home, que ya existe
    shell.ok("mkdir ./~")
    vfs = shell.vfs()
    # "~" a mitad de ruta es un nombre literal (aqui, el directorio creado arriba).
    assert vfs.path_of(vfs.resolve("./~", vfs.home)) == "/home/estudiante/~"
    assert vfs.lookup("documentos/~", vfs.home) is None
    assert vfs.lookup("~otro", vfs.home) is None


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("noexiste", VfsErrorKind.NOT_FOUND),
        ("noexiste/x", VfsErrorKind.NOT_FOUND),
        ("readme.txt/x", VfsErrorKind.NOT_A_DIRECTORY),
        ("readme.txt/", VfsErrorKind.NOT_A_DIRECTORY),
        ("readme.txt/..", VfsErrorKind.NOT_A_DIRECTORY),
        ("", VfsErrorKind.NOT_FOUND),
    ],
)
def test_resolve_errors(shell: LabShell, path: str, kind: VfsErrorKind) -> None:
    vfs = shell.vfs()
    with pytest.raises(VfsError) as info:
        vfs.resolve(path, vfs.home)
    assert info.value.kind is kind


def test_path_too_long(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_path_length=20)
    vfs = shell.vfs()
    with pytest.raises(VfsError) as info:
        vfs.lookup("a/" * 11, vfs.home)
    assert info.value.kind is VfsErrorKind.PATH_TOO_LONG


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("", VfsErrorKind.INVALID_NAME),
        (".", VfsErrorKind.INVALID_NAME),
        ("..", VfsErrorKind.INVALID_NAME),
        ("a/b", VfsErrorKind.INVALID_NAME),
        ("a\x00b", VfsErrorKind.INVALID_NAME),
        ("x" * 256, VfsErrorKind.NAME_TOO_LONG),
    ],
)
def test_invalid_names(shell: LabShell, name: str, kind: VfsErrorKind) -> None:
    vfs = shell.vfs()
    with pytest.raises(VfsError) as info:
        vfs.create_file(vfs.home, name)
    assert info.value.kind is kind


def test_name_of_255_chars_is_valid(shell: LabShell) -> None:
    vfs = shell.vfs()
    vfs.create_file(vfs.home, "x" * 255)
    shell.db.commit()
    assert shell.node("~/" + "x" * 255) is not None


# ---------------------------------------------------------------------------
# Operaciones internas
# ---------------------------------------------------------------------------
def test_create_get_list_read_write(shell: LabShell) -> None:
    vfs = shell.vfs()
    proyectos = vfs.create_directory(vfs.home, "proyectos")
    nota = vfs.create_file(proyectos, "nota.txt", "hola\n")
    vfs.create_file(proyectos, "B.txt")
    vfs.create_directory(proyectos, "a")
    shell.db.commit()
    vfs = shell.vfs()
    proyectos = vfs.resolve("~/proyectos", vfs.root)
    assert [n.name for n in vfs.children(proyectos)] == ["B.txt", "a", "nota.txt"]
    assert vfs.read(vfs.resolve("~/proyectos/nota.txt", vfs.root)) == "hola\n"
    assert vfs.get(nota.id) is not None
    vfs.write(vfs.resolve("~/proyectos/nota.txt", vfs.root), "ñandú")
    assert vfs.resolve("~/proyectos/nota.txt", vfs.root).size == len("ñandú".encode())
    with pytest.raises(VfsError) as info:
        vfs.read(proyectos)
    assert info.value.kind is VfsErrorKind.IS_A_DIRECTORY


def test_no_duplicates_in_same_directory(shell: LabShell) -> None:
    vfs = shell.vfs()
    with pytest.raises(VfsError) as info:
        vfs.create_directory(vfs.home, "documentos")
    assert info.value.kind is VfsErrorKind.ALREADY_EXISTS
    with pytest.raises(VfsError):
        vfs.create_file(vfs.home, "readme.txt")
    # El mismo nombre en otro directorio si se permite.
    vfs.create_file(vfs.resolve("descargas", vfs.home), "readme.txt")


def test_case_sensitive_names_coexist(shell: LabShell) -> None:
    shell.ok("touch Notas.txt notas.txt", "mkdir Fotos fotos")
    assert shell.out("ls") == "Fotos/\nNotas.txt\ndescargas/\ndocumentos/\nfotos/\nnotas.txt\nreadme.txt"
    result = shell.run("cat NOTAS.txt")
    assert result.exit_code == 1


def test_remove_rules(shell: LabShell) -> None:
    vfs = shell.vfs()
    vfs.remove(vfs.resolve("readme.txt", vfs.home))
    vacio = vfs.create_directory(vfs.home, "vacio")
    vfs.remove(vacio)  # un directorio vacio se puede eliminar internamente
    with pytest.raises(VfsError) as info:
        vfs.remove(vfs.resolve("documentos", vfs.home))  # no vacio
    assert info.value.kind is VfsErrorKind.IS_A_DIRECTORY
    for protected in ("/", "/home", "/home/estudiante"):
        with pytest.raises(VfsError) as info:
            vfs.remove(vfs.resolve(protected, vfs.root))
        assert info.value.kind is VfsErrorKind.PROTECTED


def test_protected_cannot_be_moved_or_renamed(shell: LabShell) -> None:
    vfs = shell.vfs()
    for protected in ("/", "/home", "/home/estudiante"):
        node = vfs.resolve(protected, vfs.root)
        with pytest.raises(VfsError) as info:
            vfs.move(node, vfs.resolve("descargas", vfs.home), "x")
        assert info.value.kind is VfsErrorKind.PROTECTED
        with pytest.raises(VfsError):
            vfs.rename(node, "otro")


def test_move_into_itself_is_rejected(shell: LabShell) -> None:
    vfs = shell.vfs()
    a = vfs.create_directory(vfs.home, "a")
    b = vfs.create_directory(a, "b")
    for target in (a, b):
        with pytest.raises(VfsError) as info:
            vfs.move(a, target, "a")
        assert info.value.kind is VfsErrorKind.INTO_ITSELF


def test_copy_and_rename(shell: LabShell) -> None:
    vfs = shell.vfs()
    readme = vfs.resolve("readme.txt", vfs.home)
    copy = vfs.copy_file(readme, vfs.resolve("descargas", vfs.home), "copia.txt")
    assert copy.content == readme.content and copy.id != readme.id
    vfs.rename(copy, "renombrado.txt")
    assert vfs.path_of(copy) == "/home/estudiante/descargas/renombrado.txt"
    with pytest.raises(VfsError):
        vfs.copy_file(vfs.resolve("documentos", vfs.home), vfs.home, "x")


# ---------------------------------------------------------------------------
# cp / mv / rm a traves del motor
# ---------------------------------------------------------------------------
def test_cp_into_directory_and_overwrite(shell: LabShell) -> None:
    shell.ok("cp readme.txt documentos")
    assert shell.node("~/documentos/readme.txt") is not None
    shell.ok("touch vacio.txt", "cp readme.txt vacio.txt")
    assert shell.node("~/vacio.txt").content == shell.node("~/readme.txt").content  # type: ignore[union-attr]
    shell.ok("cp documentos/bienvenida.txt descargas/copia.txt")
    assert shell.node("~/descargas/copia.txt") is not None


def test_mv_rename_into_dir_and_overwrite(shell: LabShell) -> None:
    shell.ok("touch a.txt", "mv a.txt b.txt")
    assert shell.node("~/a.txt") is None and shell.node("~/b.txt") is not None
    shell.ok("mv b.txt documentos")
    assert shell.node("~/documentos/b.txt") is not None
    shell.ok("touch c.txt", "mv readme.txt c.txt")
    c = shell.node("~/c.txt")
    assert c is not None and "RootQuest" in (c.content or "")
    assert shell.node("~/readme.txt") is None
    shell.ok("mkdir proyectos", "mv proyectos trabajos", "mv trabajos descargas")
    assert shell.node("~/descargas/trabajos") is not None


def test_mv_directory_into_itself_error(shell: LabShell) -> None:
    shell.ok("mkdir a", "mkdir a/b")
    for command in ("mv a a", "mv a a/b", "mv a a/b/c"):
        result = shell.run(command)
        assert result.status == "invalid_operation"
        assert result.stderr == "mv: no se puede mover 'a' a un subdirectorio de sí mismo"
    assert shell.node("~/a/b") is not None


def test_cwd_inside_moved_directory_is_updated(shell: LabShell) -> None:
    shell.ok("mkdir proyectos", "mkdir proyectos/web", "cd proyectos/web")
    shell.ok("mv /home/estudiante/proyectos /home/estudiante/descargas/trabajos")
    assert shell.cwd() == "/home/estudiante/descargas/trabajos/web"
    assert shell.out("pwd") == "/home/estudiante/descargas/trabajos/web"
    result = shell.run("mv ../../trabajos ../../renombrado")
    assert result.current_directory == "/home/estudiante/descargas/renombrado/web"
    assert result.prompt_path == "~/descargas/renombrado/web"


def test_rm_rules(shell: LabShell) -> None:
    assert shell.run("rm readme.txt").exit_code == 0
    assert shell.node("~/readme.txt") is None
    result = shell.run("rm documentos")
    assert (result.status, result.exit_code) == ("invalid_operation", 1)
    assert result.stderr == "rm: no se puede borrar 'documentos': Es un directorio"
    for path in ("/", "/home", "/home/estudiante", "~", "."):
        result = shell.run(f"rm {path}")
        assert result.exit_code == 1, path
    assert all_paths(shell) >= {"/", "/home", "/home/estudiante"}


@pytest.mark.parametrize("command", ["mv / x", "mv /home x", "mv ~ x", "mv /home/estudiante /", "mv .. x"])
def test_mv_protected(make_shell, command: str) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell()
    if command == "mv .. x":
        shell.ok("cd ~")
    result = shell.run(command)
    assert result.status == "invalid_operation"
    assert "protegido" in result.stderr
    assert all_paths(shell) == INITIAL_PATHS


# ---------------------------------------------------------------------------
# Limites
# ---------------------------------------------------------------------------
def test_node_limit(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_nodes=8)
    shell.ok("touch a b")
    result = shell.run("touch c")
    assert result.status == "invalid_operation"
    assert "límite de 8" in result.stderr
    assert shell.run("cp a c").exit_code == 1
    assert shell.run("mkdir d").exit_code == 1
    assert shell.vfs().node_count() == 8
    shell.ok("cp a b")  # sobrescribir no crea nodos


def test_depth_limit(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_depth=5)  # /home/estudiante es profundidad 2
    shell.ok("mkdir a", "mkdir a/b", "touch a/b/f")  # a=3, b=4, f=5
    result = shell.run("mkdir a/b/f2 a/b/c")
    assert result.exit_code == 0
    result = shell.run("mkdir a/b/c/d")
    assert result.status == "invalid_operation"
    assert "profundidad máxima de 5" in result.stderr
    shell.ok("mkdir x", "mkdir x/y")
    result = shell.run("mv a x/y")  # a quedaria a profundidad 5 y sus hijos a 7
    assert result.exit_code == 1 and "profundidad" in result.stderr
    assert shell.node("~/a/b/f") is not None


def test_file_size_limit(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell(max_file_size=10)
    vfs = shell.vfs()
    vfs.create_file(vfs.home, "ok.txt", "0123456789")
    with pytest.raises(VfsError) as info:
        vfs.create_file(vfs.home, "big.txt", "01234567890")
    assert info.value.kind is VfsErrorKind.FILE_TOO_LARGE
    with pytest.raises(VfsError):
        vfs.write(vfs.resolve("ok.txt", vfs.home), "ñññññññ")  # 14 bytes UTF-8


def test_history_trimmed(make_shell) -> None:  # type: ignore[no-untyped-def]
    from app.services.lab import history_service

    shell = make_shell(max_history=5)
    for i in range(8):
        shell.ok(f"touch f{i}")
    total, items = history_service.list_history(shell.db, shell.session_id, limit=50, offset=0)
    assert total == 5
    assert [item.seq for item in items] == [8, 7, 6, 5, 4]
    assert items[0].raw_input == "touch f7"


# ---------------------------------------------------------------------------
# Aislamiento y persistencia
# ---------------------------------------------------------------------------
def test_sessions_are_isolated(make_shell) -> None:  # type: ignore[no-untyped-def]
    a = make_shell()
    b = make_shell()
    a.ok("mkdir secreto", "touch secreto/clave.txt")
    assert b.run("ls secreto").exit_code == 1
    assert b.run("cat /home/estudiante/secreto/clave.txt").exit_code == 1
    assert "secreto/" not in b.out("ls")
    # Ningun id de nodo de A es visible en el VFS de B.
    a_ids = {node.id for node in a.vfs().iter_subtree(a.vfs().root)}
    b_vfs = b.vfs()
    assert all(b_vfs.get(node_id) is None for node_id in a_ids)
    assert not a_ids & {node.id for node in b_vfs.iter_subtree(b_vfs.root)}


def test_state_persists_in_database(make_shell) -> None:  # type: ignore[no-untyped-def]
    shell = make_shell()
    shell.ok("mkdir proyectos", "cd proyectos", "touch notas.txt")
    shell.close()
    db_session.engine.dispose()  # simula un reinicio del proceso
    with db_session.SessionLocal() as db:
        vfs = VirtualFileSystem.load(db, shell.session_id, shell.limits)
        assert vfs.lookup("/home/estudiante/proyectos/notas.txt", vfs.root) is not None
        from app.models.lab import LabSession

        lab_session = db.get(LabSession, shell.session_id)
        assert lab_session is not None
        assert vfs.path_of(vfs.get(lab_session.cwd_node_id)) == "/home/estudiante/proyectos"  # type: ignore[arg-type]


def test_unique_constraint_in_database(shell: LabShell) -> None:
    from datetime import UTC, datetime

    from sqlalchemy.exc import IntegrityError

    home = shell.node("/home/estudiante")
    assert home is not None
    now = datetime.now(UTC)
    shell.db.add(
        LabNode(
            id="dup-node", session_id=shell.session_id, parent_id=home.id, name="readme.txt",
            node_type="file", content="", size=0, created_at=now, modified_at=now,
        )
    )
    with pytest.raises(IntegrityError):
        shell.db.flush()
    shell.db.rollback()


def test_foreign_keys_enabled(shell: LabShell) -> None:
    from sqlalchemy import text

    assert shell.db.execute(text("PRAGMA foreign_keys")).scalar() == 1
