"""API REST /api/v1/lab (contrato §7 y §8)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.database import session as db_session
from app.models.lab import LabCommandExecution, LabNode, LabSession
from app.services.lab.initial_content import README_TXT
from tests.lab_support import LAB, execute, lab_client, new_session

EXECUTE_KEYS = {
    "execution_id", "success", "command", "parsed", "status", "stdout", "stderr", "exit_code",
    "current_directory", "prompt_path", "previous_directory", "filesystem_changed",
    "clear_terminal", "duration_ms", "created_at",
}
STATE_KEYS = {
    "session_id", "current_directory", "prompt_path", "home_directory", "created_at",
    "last_activity_at", "node_count", "history_count", "environment", "personal", "limits",
}
RECORD_KEYS = {
    "execution_id", "seq", "raw_input", "command", "args", "cwd_before", "cwd_after", "stdout",
    "stderr", "exit_code", "status", "filesystem_changed", "duration_ms", "created_at",
}


@pytest.fixture
def lab() -> Any:
    with lab_client() as client:
        yield client


@pytest.fixture
def sess(lab: TestClient) -> tuple[str, dict[str, str]]:
    return new_session(lab)


def _count_sessions() -> int:
    with db_session.SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(LabSession)) or 0


# ---------------------------------------------------------------------------
# Sesiones y autorizacion
# ---------------------------------------------------------------------------
def test_create_session(lab: TestClient) -> None:
    r = lab.post(f"{LAB}/sessions")
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {
        "session_id", "token", "current_directory", "prompt_path", "home_directory",
        "created_at", "last_activity_at", "environment", "personal",
    }
    assert len(body["session_id"]) == 36 and body["session_id"].count("-") == 4
    assert len(body["token"]) >= 40
    assert (body["current_directory"], body["prompt_path"], body["home_directory"]) == (
        "/home/estudiante", "~", "/home/estudiante",
    )
    assert body["created_at"].endswith("Z")


def test_get_session_state(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    r = lab.get(f"{LAB}/sessions/{sid}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == STATE_KEYS
    assert body["node_count"] == 6 and body["history_count"] == 0 and body["personal"] is False
    assert body["limits"] == {
        "max_command_length": 500, "max_nodes": 500, "max_depth": 16,
        "max_history": 1000, "max_file_size": 65536,
    }


@pytest.mark.parametrize(
    ("method", "suffix", "payload"),
    [
        ("get", "", None),
        ("post", "/execute", {"command": "ls"}),
        ("get", "/filesystem", None),
        ("get", "/history", None),
        ("post", "/reset", {"confirm": True}),
    ],
)
def test_authorization_errors(
    lab: TestClient, sess: tuple[str, dict[str, str]], method: str, suffix: str, payload: Any
) -> None:
    sid, headers = sess
    other_sid, other_headers = new_session(lab)
    call = getattr(lab, method)
    kwargs = {"json": payload} if payload is not None else {}

    r = call(f"{LAB}/sessions/{sid}{suffix}", **kwargs)
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "lab_token_missing"
    assert r.json()["detail"]["message"]

    r = call(f"{LAB}/sessions/{sid}{suffix}", headers=other_headers, **kwargs)  # token de B en A
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "lab_token_invalid"

    r = call(f"{LAB}/sessions/{sid}{suffix}", headers={"X-Lab-Token": "x"}, **kwargs)
    assert r.status_code == 403

    r = call(f"{LAB}/sessions/00000000-0000-4000-8000-000000000000{suffix}", headers=headers, **kwargs)
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "lab_session_not_found"
    assert other_sid != sid


def test_expired_session_is_not_found_and_purged(lab: TestClient) -> None:
    sid, headers = new_session(lab)
    with db_session.SessionLocal() as db:
        db.execute(
            update(LabSession)
            .where(LabSession.id == sid)
            .values(last_activity_at=datetime.now(UTC) - timedelta(days=31))
        )
        db.commit()
    assert lab.get(f"{LAB}/sessions/{sid}", headers=headers).status_code == 404
    new_session(lab)  # crear purga las caducadas
    with db_session.SessionLocal() as db:
        assert db.get(LabSession, sid) is None
        nodes = db.scalar(select(func.count()).select_from(LabNode).where(LabNode.session_id == sid))
        assert nodes == 0  # ON DELETE CASCADE


def test_capacity_reached_returns_503() -> None:
    current = _count_sessions()
    with lab_client(LAB_MAX_SESSIONS=current + 1) as client:
        new_session(client)
        r = client.post(f"{LAB}/sessions")
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "lab_capacity_reached"
    assert r.json()["detail"]["message"]
    assert _count_sessions() == current + 1


# ---------------------------------------------------------------------------
# Ejecucion
# ---------------------------------------------------------------------------
def test_execute_success_shape(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    body = execute(lab, sid, headers, "mkdir proyectos")
    assert set(body) == EXECUTE_KEYS
    assert body["success"] is True and body["status"] == "success" and body["exit_code"] == 0
    assert body["parsed"] == {"name": "mkdir", "args": ["proyectos"]}
    assert body["command"] == "mkdir proyectos"
    assert (body["stdout"], body["stderr"]) == ("", "")
    assert body["filesystem_changed"] is True and body["clear_terminal"] is False
    assert body["previous_directory"] == body["current_directory"] == "/home/estudiante"
    assert body["prompt_path"] == "~"
    assert isinstance(body["duration_ms"], float) and body["duration_ms"] >= 0
    assert body["created_at"].endswith("Z")


@pytest.mark.parametrize(
    ("command", "status", "exit_code", "parsed"),
    [
        ("cat nada.txt", "invalid_operation", 1, {"name": "cat", "args": ["nada.txt"]}),
        ("vim x", "unknown_command", 127, None),
        ("ls -l", "unsupported", 2, {"name": "ls", "args": ["-l"]}),
        ("ls | wc", "syntax_error", 2, None),
        ('touch "x', "syntax_error", 2, None),
        ("mkdir", "syntax_error", 2, {"name": "mkdir", "args": []}),
    ],
)
def test_execute_failures_are_http_200(
    lab: TestClient, sess: tuple[str, dict[str, str]], command: str, status: str, exit_code: int, parsed: Any
) -> None:
    sid, headers = sess
    body = execute(lab, sid, headers, command)
    assert (body["status"], body["exit_code"], body["success"], body["parsed"]) == (status, exit_code, False, parsed)
    assert body["stderr"] and body["execution_id"] is not None


def test_execute_empty(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    body = execute(lab, sid, headers, "   ")
    assert (body["status"], body["execution_id"], body["parsed"], body["success"]) == ("empty", None, None, True)
    assert lab.get(f"{LAB}/sessions/{sid}/history", headers=headers).json()["total"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"command": "ls", "extra": 1},
        {"command": 123},
        {"command": None},
        {"command": ["ls"]},
        {"command": "a" * 501},
    ],
)
def test_execute_validation_422(lab: TestClient, sess: tuple[str, dict[str, str]], payload: Any) -> None:
    sid, headers = sess
    r = lab.post(f"{LAB}/sessions/{sid}/execute", json=payload, headers=headers)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], list)


def test_execute_exactly_max_length_is_accepted(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    body = execute(lab, sid, headers, "touch " + "a" * 494)
    assert body["status"] == "invalid_operation"  # nombre > 255: error del VFS, no 422


def test_command_length_follows_settings() -> None:
    with lab_client(LAB_MAX_COMMAND_LENGTH=10) as client:
        sid, headers = new_session(client)
        r = client.post(f"{LAB}/sessions/{sid}/execute", json={"command": "touch abcdefgh"}, headers=headers)
        assert r.status_code == 422
        assert r.json()["detail"][0]["loc"] == ["body", "command"]
        assert client.get(f"{LAB}/sessions/{sid}", headers=headers).json()["limits"]["max_command_length"] == 10


# ---------------------------------------------------------------------------
# Filesystem, historial y comandos
# ---------------------------------------------------------------------------
def test_filesystem_tree(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    for command in ("touch a.txt", "mkdir zeta", "mkdir Beta", "cd documentos"):
        execute(lab, sid, headers, command)
    r = lab.get(f"{LAB}/sessions/{sid}/filesystem", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["current_directory"] == "/home/estudiante/documentos"
    root = body["root"]
    assert (root["name"], root["path"], root["type"]) == ("/", "/", "directory")
    assert set(root) == {"name", "path", "type", "size", "created_at", "modified_at", "children"}
    home = root["children"][0]
    assert (home["name"], home["path"]) == ("home", "/home")
    estudiante = home["children"][0]
    assert [c["name"] for c in estudiante["children"]] == [
        "Beta", "descargas", "documentos", "zeta", "a.txt", "readme.txt",
    ]
    readme = estudiante["children"][-1]
    assert readme["type"] == "file" and readme["children"] is None and "content" not in readme
    assert readme["size"] == len(README_TXT.encode("utf-8"))
    assert readme["path"] == "/home/estudiante/readme.txt"
    assert "Bienvenido" not in r.text  # nunca se envia el contenido


def test_history_pagination(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    for i in range(7):
        execute(lab, sid, headers, f"touch f{i}")
    r = lab.get(f"{LAB}/sessions/{sid}/history", headers=headers)
    body = r.json()
    assert (body["total"], body["limit"], body["offset"], len(body["items"])) == (7, 50, 0, 7)
    assert set(body["items"][0]) == RECORD_KEYS
    assert [item["seq"] for item in body["items"]] == [7, 6, 5, 4, 3, 2, 1]
    assert body["items"][0]["raw_input"] == "touch f6" and body["items"][0]["args"] == ["f6"]
    page = lab.get(f"{LAB}/sessions/{sid}/history?limit=3&offset=2", headers=headers).json()
    assert (page["total"], page["limit"], page["offset"]) == (7, 3, 2)
    assert [item["raw_input"] for item in page["items"]] == ["touch f4", "touch f3", "touch f2"]
    assert lab.get(f"{LAB}/sessions/{sid}/history?offset=10", headers=headers).json()["items"] == []


@pytest.mark.parametrize("query", ["limit=0", "limit=201", "offset=-1", "limit=abc"])
def test_history_query_limits(lab: TestClient, sess: tuple[str, dict[str, str]], query: str) -> None:
    sid, headers = sess
    assert lab.get(f"{LAB}/sessions/{sid}/history?{query}", headers=headers).status_code == 422


def test_history_limit_200_ok(lab: TestClient, sess: tuple[str, dict[str, str]]) -> None:
    sid, headers = sess
    assert lab.get(f"{LAB}/sessions/{sid}/history?limit=200", headers=headers).status_code == 200


def test_history_trimmed_via_settings() -> None:
    with lab_client(LAB_MAX_HISTORY=3) as client:
        sid, headers = new_session(client)
        for i in range(5):
            execute(client, sid, headers, f"touch f{i}")
        body = client.get(f"{LAB}/sessions/{sid}/history", headers=headers).json()
    assert body["total"] == 3
    assert [item["seq"] for item in body["items"]] == [5, 4, 3]


def test_commands_endpoint(lab: TestClient) -> None:
    r = lab.get(f"{LAB}/commands")
    assert r.status_code == 200
    commands = r.json()["commands"]
    assert len(commands) == 12
    assert [c["name"] for c in commands] == [
        "mkdir", "touch", "ls", "cd", "pwd", "rm", "rmdir", "cp", "mv", "cat", "clear", "help",
    ]
    intents = {c["name"]: c["related_intent"] for c in commands}
    assert intents == {
        "mkdir": "crear_directorio", "touch": "crear_archivo", "ls": "listar_archivos",
        "cd": "cambiar_directorio", "pwd": "consultar_ubicacion", "rm": "eliminar_archivo",
        "cp": "copiar_archivo", "mv": "mover_archivo", "cat": "leer_archivo",
        "clear": "limpiar_terminal", "help": None, "rmdir": None,
    }
    for command in commands:
        assert set(command) == {"name", "summary", "usage", "examples", "notes", "related_intent"}
        assert command["summary"] and command["usage"].startswith(command["name"]) and command["examples"]
    assert commands[0]["usage"] == "mkdir DIRECTORIO..." and "mkdir proyectos" in commands[0]["examples"]


def test_related_intents_exist_in_educational_catalog() -> None:
    """Los intents copiados como constantes existen en el catalogo de ML (sin importarlo en app/)."""
    from machine_learning.educational_model.catalog import CATALOG  # type: ignore[import-not-found]

    from app.services.lab.commands import COMMAND_REGISTRY

    for spec in COMMAND_REGISTRY.values():
        if spec.related_intent is not None:
            assert spec.related_intent in CATALOG
            assert CATALOG[spec.related_intent]["command"] == spec.name


# ---------------------------------------------------------------------------
# Reset
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("payload", [{}, {"confirm": False}, {"confirm": "true"}, {"confirm": True, "x": 1}])
def test_reset_requires_confirm(lab: TestClient, sess: tuple[str, dict[str, str]], payload: Any) -> None:
    sid, headers = sess
    assert lab.post(f"{LAB}/sessions/{sid}/reset", json=payload, headers=headers).status_code == 422


def test_reset_restores_only_that_session(lab: TestClient) -> None:
    sid, headers = new_session(lab)
    other, other_headers = new_session(lab)
    for command in ("mkdir proyectos", "cd proyectos", "touch x", "rm ../readme.txt"):
        execute(lab, sid, headers, command)
    execute(lab, other, other_headers, "mkdir propio")
    r = lab.post(f"{LAB}/sessions/{sid}/reset", json={"confirm": True}, headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == STATE_KEYS
    assert (body["current_directory"], body["prompt_path"], body["node_count"], body["history_count"]) == (
        "/home/estudiante", "~", 6, 0,
    )
    assert execute(lab, sid, headers, "ls")["stdout"] == "descargas/\ndocumentos/\nreadme.txt"
    assert execute(lab, sid, headers, "ls")["current_directory"] == "/home/estudiante"
    history = lab.get(f"{LAB}/sessions/{sid}/history", headers=headers).json()
    assert history["total"] == 2 and history["items"][0]["seq"] == 2
    # La otra sesion no se toca.
    assert "propio/" in execute(lab, other, other_headers, "ls")["stdout"]
    assert lab.get(f"{LAB}/sessions/{other}/history", headers=other_headers).json()["total"] == 2
    # El token sigue siendo valido tras el reset.
    assert lab.get(f"{LAB}/sessions/{sid}", headers=headers).status_code == 200


# ---------------------------------------------------------------------------
# Persistencia y demo
# ---------------------------------------------------------------------------
def test_state_persists_after_app_restart() -> None:
    with lab_client() as client:
        sid, headers = new_session(client)
        for command in ("mkdir proyectos", "cd proyectos", "touch notas.txt"):
            execute(client, sid, headers, command)
        tree_before = client.get(f"{LAB}/sessions/{sid}/filesystem", headers=headers).json()
    db_session.engine.dispose()  # reinicio: se cierran las conexiones
    with lab_client() as client:
        state = client.get(f"{LAB}/sessions/{sid}", headers=headers).json()
        assert (state["current_directory"], state["prompt_path"], state["history_count"]) == (
            "/home/estudiante/proyectos", "~/proyectos", 3,
        )
        assert client.get(f"{LAB}/sessions/{sid}/filesystem", headers=headers).json() == tree_before
        assert execute(client, sid, headers, "ls")["stdout"] == "notas.txt"


DEMO: list[tuple[str, str, str, bool]] = [
    # (orden, stdout esperado, cwd tras la orden, filesystem_changed)
    ("pwd", "/home/estudiante", "/home/estudiante", False),
    ("ls", "descargas/\ndocumentos/\nreadme.txt", "/home/estudiante", False),
    ("mkdir proyectos", "", "/home/estudiante", True),
    ("cd proyectos", "", "/home/estudiante/proyectos", False),
    ("touch notas.txt", "", "/home/estudiante/proyectos", True),
    ("ls", "notas.txt", "/home/estudiante/proyectos", False),
    ("cp notas.txt copia.txt", "", "/home/estudiante/proyectos", True),
    ("mv copia.txt tareas.txt", "", "/home/estudiante/proyectos", True),
    ("ls", "notas.txt\ntareas.txt", "/home/estudiante/proyectos", False),
    ("rm tareas.txt", "", "/home/estudiante/proyectos", True),
    ("ls", "notas.txt", "/home/estudiante/proyectos", False),
    ("cd ..", "", "/home/estudiante", False),
    ("cat readme.txt", README_TXT.removesuffix("\n"), "/home/estudiante", False),
    ("clear", "", "/home/estudiante", False),
]

HELP_STDOUT = "\n".join(
    [
        "Comandos disponibles en el simulador de RootQuest:",
        "  mkdir   Crea directorios",
        "  touch   Crea archivos vacíos o actualiza su fecha",
        "  ls      Lista el contenido de un directorio",
        "  cd      Cambia el directorio actual",
        "  pwd     Muestra el directorio actual",
        "  rm      Elimina archivos; con -r elimina carpetas y su contenido",
        "  rmdir   Elimina carpetas vacías",
        "  cp      Copia archivos",
        "  mv      Mueve o renombra archivos y directorios",
        "  cat     Muestra el contenido de archivos",
        "  clear   Limpia la pantalla de la terminal",
        "  help    Muestra la ayuda de los comandos",
        "Escribe «help COMANDO» para ver la ayuda detallada de un comando.",
    ]
)


def test_demo_sequence(lab: TestClient) -> None:
    sid, headers = new_session(lab)
    expected = [*DEMO, ("help", HELP_STDOUT, "/home/estudiante", False)]
    previous = "/home/estudiante"
    for command, stdout, cwd, changed in expected:
        body = execute(lab, sid, headers, command)
        assert body["status"] == "success", (command, body["stderr"])
        assert body["stdout"] == stdout, command
        assert body["stderr"] == ""
        assert body["current_directory"] == cwd, command
        assert body["previous_directory"] == previous, command
        assert body["filesystem_changed"] is changed, command
        assert body["clear_terminal"] is (command == "clear")
        previous = cwd

    history = lab.get(f"{LAB}/sessions/{sid}/history?limit=200", headers=headers).json()
    assert history["total"] == 15
    items = list(reversed(history["items"]))
    assert [item["raw_input"] for item in items] == [c for c, *_ in expected]
    assert [item["seq"] for item in items] == list(range(1, 16))
    befores = ["/home/estudiante"] + [cwd for _, _, cwd, _ in expected[:-1]]
    assert [item["cwd_before"] for item in items] == befores
    assert [item["cwd_after"] for item in items] == [cwd for _, _, cwd, _ in expected]
    assert all(item["status"] == "success" and item["exit_code"] == 0 for item in items)
    assert items[6]["command"] == "cp" and items[6]["args"] == ["notas.txt", "copia.txt"]

    with db_session.SessionLocal() as db:
        count = db.scalar(
            select(func.count()).select_from(LabCommandExecution).where(LabCommandExecution.session_id == sid)
        )
    assert count == 15


# ---------------------------------------------------------------------------
# Endpoints previos sin cambios
# ---------------------------------------------------------------------------
def test_health_unchanged(lab: TestClient) -> None:
    r = lab.get("/api/v1/health")
    assert r.status_code == 200
    assert set(r.json()) == {"status", "app", "version", "environment", "database", "timestamp"}
    assert r.json()["database"] == {"status": "ok", "engine": "sqlite"}


def test_ai_endpoints_still_respond(lab: TestClient) -> None:
    status = lab.get("/api/v1/ai/status")
    assert status.status_code == 200
    assert set(status.json()["models"]) == {"educational", "adaptive"}
    # Sin artefactos en los tests: el motor educativo responde 503 como antes.
    r = lab.post("/api/v1/ai/educational/predict", json={"text": "crear carpeta"})
    assert r.status_code == 503
    assert lab.get("/api/v1/ai/metrics").status_code == 200


def test_openapi_lists_lab_routes(lab: TestClient) -> None:
    paths = lab.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/lab/sessions",
        "/api/v1/lab/sessions/{session_id}",
        "/api/v1/lab/sessions/{session_id}/execute",
        "/api/v1/lab/sessions/{session_id}/filesystem",
        "/api/v1/lab/sessions/{session_id}/history",
        "/api/v1/lab/sessions/{session_id}/reset",
        "/api/v1/lab/commands",
    ):
        assert path in paths
