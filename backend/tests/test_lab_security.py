"""Seguridad del laboratorio: nada se ejecuta ni toca el sistema de archivos real."""

from __future__ import annotations

import ast
import uuid
from pathlib import Path

import pytest

from app.core.config import BACKEND_DIR
from tests.lab_support import LabShell, execute, lab_client, new_session

LAB_SOURCES = sorted((BACKEND_DIR / "app" / "services" / "lab").rglob("*.py")) + [
    BACKEND_DIR / "app" / "api" / "v1" / "endpoints" / "lab.py"
]
FORBIDDEN_MODULES = {
    "subprocess", "os", "pty", "shutil", "pathlib", "io", "socket", "ctypes", "tempfile",
    "glob", "multiprocessing", "importlib", "pickle", "marshal", "builtins",
}
FORBIDDEN_CALLS = {"eval", "exec", "system", "open", "compile", "__import__", "popen", "spawn"}


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FORBIDDEN_MODULES:
                    found.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in FORBIDDEN_MODULES:
                found.append(f"from {node.module} import ...")
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if name in FORBIDDEN_CALLS:
                found.append(f"call {name}()")
        elif isinstance(node, ast.Name) and node.id in {"eval", "exec", "__import__"}:
            found.append(f"name {node.id}")
    return found


def test_lab_sources_exist() -> None:
    names = {p.name for p in LAB_SOURCES}
    assert {"parser.py", "vfs.py", "engine.py", "session_service.py", "history_service.py", "lab.py"} <= names
    assert len([p for p in LAB_SOURCES if p.parent.name == "commands"]) >= 12


@pytest.mark.parametrize("path", LAB_SOURCES, ids=lambda p: p.name)
def test_no_dangerous_imports_or_calls(path: Path) -> None:
    assert _violations(path) == [], path


def test_detector_catches_violations(tmp_path: Path) -> None:
    sample = tmp_path / "bad.py"
    sample.write_text(
        "import subprocess\nfrom os import system\nimport shutil\neval('1')\nopen('x')\nx.system('ls')\n",
        encoding="utf-8",
    )
    found = set(_violations(sample))
    assert {
        "import subprocess", "from os import ...", "import shutil",
        "call eval()", "call open()", "call system()", "name eval",
    } == found


HOSTILE_PATHS = [
    "../../../../etc/passwd",
    "/etc/passwd",
    "/etc/shadow",
    "C:\\Windows\\System32",
    "'C:\\Windows'",
    "../../../../../../../../Windows/win.ini",
    "/proc/self/environ",
    "~root/.ssh/id_rsa",
    "..\\..\\..\\backend\\.env",
    "/dev/null",
]


@pytest.mark.parametrize("path", HOSTILE_PATHS)
def test_hostile_paths_resolve_only_inside_vfs(shell: LabShell, path: str) -> None:
    for command in (f"cat {path}", f"ls {path}", f"cd {path}", f"rm {path}"):
        r = shell.run(command)
        assert r.exit_code == 1, command
        assert "No existe el archivo o el directorio" in r.stderr
    assert shell.cwd() == "/home/estudiante"


def test_root_of_vfs_only_contains_home(shell: LabShell) -> None:
    assert shell.out("ls /") == "home/"
    assert shell.out("ls ../../../../..") == "home/"
    assert shell.out("cd ../../../../../..") == ""
    assert shell.out("pwd") == "/"


def test_commands_never_touch_host_disk(temp_database: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    marker = f"rq_sentinel_{uuid.uuid4().hex}"
    watched = [tmp_path, BACKEND_DIR, BACKEND_DIR.parent, temp_database.parent]
    before = {d: sorted(p.name for p in d.iterdir()) for d in watched}
    shell = LabShell()
    try:
        for command in (
            f"touch {marker}.txt",
            f"mkdir {marker}",
            f"touch /{marker}.txt",
            f"cp readme.txt ../../{marker}.copy",
            f"mv documentos ../../{marker}_dir",
            "touch ../../../../etc/rq_should_not_exist",
            "mkdir /tmp",
            "touch /tmp/x",
        ):
            shell.run(command)
    finally:
        shell.close()
    after = {d: sorted(p.name for p in d.iterdir()) for d in watched}
    db_files = {temp_database.name, temp_database.name + "-journal", temp_database.name + "-wal"}
    for directory in watched:
        new = set(after[directory]) - set(before[directory]) - db_files
        assert not new, (directory, new)
        assert not any(marker in name for name in after[directory])
    assert not (Path("/etc") / "rq_should_not_exist").exists()


def test_api_does_not_echo_token_or_hash() -> None:
    with lab_client() as client:
        session_id, headers = new_session(client)
        token = headers["X-Lab-Token"]
        state = client.get(f"/api/v1/lab/sessions/{session_id}", headers=headers).text
        result = execute(client, session_id, headers, "ls")
        history = client.get(f"/api/v1/lab/sessions/{session_id}/history", headers=headers).text
    for text in (state, str(result), history):
        assert token not in text
        assert "token_hash" not in text


def test_token_stored_only_as_sha256() -> None:
    import hashlib

    from app.database import session as db_session
    from app.models.lab import LabSession

    with lab_client() as client:
        session_id, headers = new_session(client)
    with db_session.SessionLocal() as db:
        stored = db.get(LabSession, session_id)
        assert stored is not None
        assert stored.token_hash == hashlib.sha256(headers["X-Lab-Token"].encode()).hexdigest()
        assert stored.token_hash != headers["X-Lab-Token"]
