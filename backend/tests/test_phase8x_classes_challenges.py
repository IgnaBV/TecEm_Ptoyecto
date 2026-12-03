"""Docentes, clases y retos personalizados (Fases 8.1 a 8.3, docs/CONTRACT_PHASE8_X.md).

Pruebas tipo SQA sobre la API real: permisos y aislamiento entre clases, invitaciones,
validacion de retos, versiones, vista previa del docente, evaluacion automatica, limites
(intentos, fechas, tiempo), puntos sin duplicar, bonificaciones, ranking propio de la
clase, analitica, modos del tutor y un reto completo de extremo a extremo.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.services.lab.limits import utc_now
from app.database.roles import set_role
from app.main import create_app
from app.models.classroom import ChallengeAttempt, ClassPointTransaction
from app.services.ai.registry import get_ai_registry
from app.services.auth.rate_limit import reset_rate_limits
from app.services.classroom.spec import SpecError, parse_spec
from tests.ai_fakes import FakeAdaptivePredictor, make_registry
from tests.missions_support import API, PASSWORD, open_session

HOME = "/home/estudiante"

# Reto de ejemplo de la propuesta: organizar los archivos de una empresa.
COMPANY_SPEC: dict[str, Any] = {
    "title": "Organiza la empresa",
    "description": "Ordena los documentos de la empresa.",
    "instructions": "Crea la carpeta archivo, mueve el informe, copia el contrato y borra el temporal.",
    "learning_goals": "mkdir, mv, cp y rm",
    "difficulty": 4,
    "base_points": 500,
    "initial_fs": [
        {"path": "empresa/informe.txt", "type": "file", "content": "ventas 2026"},
        {"path": "empresa/contrato.txt", "type": "file", "content": "clausulas"},
        {"path": "empresa/temporal.tmp", "type": "file", "content": ""},
    ],
    "objectives": [
        {
            "description": "Crea la carpeta empresa/archivo",
            "conditions": [{"kind": "path_exists", "path": "empresa/archivo", "node_type": "directory"}],
        },
        {
            "description": "Mueve el informe a empresa/archivo",
            "conditions": [
                {"kind": "path_exists", "path": "empresa/archivo/informe.txt", "node_type": "file"},
                {"kind": "path_absent", "path": "empresa/informe.txt"},
            ],
        },
        {
            "description": "Haz una copia del contrato en empresa/archivo",
            "conditions": [
                {"kind": "file_content_equals", "path": "empresa/archivo/contrato.txt", "content": "clausulas"},
                {"kind": "path_exists", "path": "empresa/contrato.txt"},
            ],
        },
        {
            "description": "Elimina el archivo temporal",
            "conditions": [{"kind": "path_absent", "path": "empresa/temporal.tmp"}],
        },
    ],
    "hints": ["Usa mkdir para crear carpetas.", "mv mueve y cp copia."],
    "assistance": {"tutor": "conceptual", "autonomy_bonus_pct": 20},
}

SOLUTION = [
    "cd empresa",
    "mkdir archivo",
    "mv informe.txt archivo",
    "cp contrato.txt archivo",
    "rm temporal.tmp",
]

SIMPLE_SPEC: dict[str, Any] = {
    "title": "Crea una carpeta",
    "difficulty": 2,
    "base_points": 100,
    "objectives": [
        {"description": "Crea la carpeta notas", "conditions": [{"kind": "path_exists", "path": "notas"}]}
    ],
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
class User:
    def __init__(self, client: TestClient, auth: dict[str, Any]) -> None:
        self.client = client
        self.auth = auth
        self.username: str = auth["user"]["username"]

    @property
    def h(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.auth["csrf_token"]}

    def get(self, path: str) -> Any:
        return self.client.get(f"{API}{path}")

    def post(self, path: str, json: Any | None = None) -> Any:
        return self.client.post(f"{API}{path}", json=json if json is not None else {}, headers=self.h)

    def patch(self, path: str, json: Any) -> Any:
        return self.client.patch(f"{API}{path}", json=json, headers=self.h)


@contextmanager
def world(adaptive: Any | None = None) -> Iterator[Any]:
    """Una app compartida; ``make(role)`` crea un usuario con su propio cliente (cookies)."""
    app = create_app()
    registry = make_registry(adaptive=adaptive)
    app.dependency_overrides[get_ai_registry] = lambda: registry
    clients: list[TestClient] = []

    def make(role: str = "STUDENT", label: str = "Persona") -> User:
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        tag = uuid.uuid4().hex[:10]
        reset_rate_limits()  # muchos registros desde la misma IP de prueba
        response = client.post(
            f"{API}/auth/register",
            json={"display_name": label, "username": f"cls{tag}", "email": f"cls{tag}@example.com",
                  "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        user = User(client, response.json())
        if role != "STUDENT":
            set_role(user.username, role)
        return user

    try:
        yield make
    finally:
        for client in clients:
            client.__exit__(None, None, None)


def code(response: Any) -> str:
    return response.json()["detail"]["code"]


def new_class(teacher: User, name: str = "Linux 101") -> dict[str, Any]:
    response = teacher.post("/classes", {"name": name, "description": "Curso de prueba"})
    assert response.status_code == 201, response.text
    return response.json()


def enroll(student: User, klass: dict[str, Any]) -> None:
    response = student.post("/classes/join", {"code": klass["invite_code"]})
    assert response.status_code == 200, response.text


def new_challenge(
    teacher: User, class_id: str, spec: dict[str, Any] | None = None, schedule: dict[str, Any] | None = None,
    publish: bool = True,
) -> dict[str, Any]:
    body: dict[str, Any] = {"spec": spec or COMPANY_SPEC}
    if schedule:
        body["schedule"] = schedule
    response = teacher.post(f"/classes/{class_id}/challenges", body)
    assert response.status_code == 201, response.text
    challenge = response.json()
    if publish:
        published = teacher.post(f"/classes/{class_id}/challenges/{challenge['id']}/publish")
        assert published.status_code == 200, published.text
        challenge = published.json()
    return challenge


def start(user: User, class_id: str, challenge_id: str, preview: bool = False) -> Any:
    return user.post(f"/classes/{class_id}/challenges/{challenge_id}/start", {"preview": preview})


def run(user: User, attempt_id: str, *commands: str) -> Any:
    last = None
    for command in commands:
        last = user.post(f"/challenge-attempts/{attempt_id}/execute", {"command": command})
        assert last.status_code == 200, last.text
    return last


def solve(user: User, class_id: str, challenge_id: str, commands: list[str] = SOLUTION) -> dict[str, Any]:
    started = start(user, class_id, challenge_id)
    assert started.status_code in (200, 201), started.text
    attempt_id = started.json()["attempt_id"]
    run(user, attempt_id, *commands)
    validated = user.post(f"/challenge-attempts/{attempt_id}/validate")
    assert validated.status_code == 200, validated.text
    return validated.json()


# ---------------------------------------------------------------------------
# 8.1 Cuentas docentes
# ---------------------------------------------------------------------------
def test_student_cannot_create_classes_until_an_admin_approves_the_request() -> None:
    with world() as make:
        student = make()
        admin = make("ADMIN")

        denied = student.post("/classes", {"name": "Mi clase"})
        assert denied.status_code == 403 and code(denied) == "teacher_required"

        requested = student.post("/teachers/request", {"message": "Doy clases de informática"})
        assert requested.status_code == 201
        assert requested.json()["request"]["status"] == "pending"
        again = student.post("/teachers/request", {"message": "otra vez"})
        assert again.status_code == 409 and code(again) == "teacher_request_exists"

        # Un estudiante no ve ni decide solicitudes.
        assert student.get("/admin/teacher-requests").status_code == 403
        listing = admin.get("/admin/teacher-requests").json()["items"]
        mine = next(item for item in listing if item["username"] == student.username)
        assert "email" not in mine
        decided = admin.post(f"/admin/teacher-requests/{mine['id']}/approve")
        assert decided.status_code == 200 and decided.json()["status"] == "approved"

        status = student.get("/teachers/me").json()
        assert status["is_teacher"] is True and status["role"] == "TEACHER"
        assert student.post("/classes", {"name": "Mi clase"}).status_code == 201


def test_rejected_request_keeps_the_student_role() -> None:
    with world() as make:
        student, admin = make(), make("ADMIN")
        student.post("/teachers/request", {"message": ""})
        request_id = student.get("/teachers/me").json()["request"]["id"]
        assert admin.post(f"/admin/teacher-requests/{request_id}/reject").json()["status"] == "rejected"
        assert student.get("/teachers/me").json()["is_teacher"] is False
        assert admin.post(f"/admin/teacher-requests/{request_id}/explode").status_code == 404


def test_mutations_require_the_csrf_token() -> None:
    with world() as make:
        teacher = make("TEACHER")
        response = teacher.client.post(f"{API}/classes", json={"name": "Sin token"})
        assert response.status_code == 403


def test_role_cli_rejects_unknown_users_and_roles() -> None:
    with pytest.raises(LookupError):
        set_role("no-existe-este-usuario", "ADMIN")
    with pytest.raises(ValueError):
        set_role("da-igual", "ROOT")


# ---------------------------------------------------------------------------
# 8.1 Clases e invitaciones
# ---------------------------------------------------------------------------
def test_invite_code_flow_and_isolation_between_classes() -> None:
    with world() as make:
        teacher, other_teacher = make("TEACHER"), make("TEACHER")
        student, outsider = make(), make()
        klass = new_class(teacher)
        assert len(klass["invite_code"]) == 8 and klass["role"] == "teacher"

        assert student.post("/classes/join", {"code": "ZZZZZZZZ"}).status_code == 404
        enroll(student, klass)
        dup = student.post("/classes/join", {"code": klass["invite_code"].lower()})
        assert dup.status_code == 409 and code(dup) == "already_member"
        own = teacher.post("/classes/join", {"code": klass["invite_code"]})
        assert own.status_code == 409

        detail = student.get(f"/classes/{klass['id']}").json()
        assert detail["role"] == "student" and detail["invite_code"] is None

        # Fuera de la clase todo es 404 (no se revela que exista).
        for user in (outsider, other_teacher):
            assert user.get(f"/classes/{klass['id']}").status_code == 404
            assert user.get(f"/classes/{klass['id']}/ranking").status_code == 404
            assert user.patch(f"/classes/{klass['id']}", {"name": "Robada"}).status_code in (403, 404)
        assert student.get(f"/classes/{klass['id']}/analytics").status_code in (403, 404)
        assert student.patch(f"/classes/{klass['id']}", {"name": "Mía"}).status_code in (403, 404)

        listed = {item["id"]: item for item in student.get("/classes").json()["items"]}
        assert listed[klass["id"]]["role"] == "student" and listed[klass["id"]]["invite_code"] is None


def test_teacher_can_disable_and_regenerate_the_invite_code() -> None:
    with world() as make:
        teacher, late, later = make("TEACHER"), make(), make()
        klass = new_class(teacher)
        teacher.patch(f"/classes/{klass['id']}", {"invite_enabled": False})
        assert late.post("/classes/join", {"code": klass["invite_code"]}).status_code == 404
        teacher.patch(f"/classes/{klass['id']}", {"invite_enabled": True})
        renewed = teacher.post(f"/classes/{klass['id']}/invite-code").json()
        assert renewed["invite_code"] != klass["invite_code"]
        assert later.post("/classes/join", {"code": klass["invite_code"]}).status_code == 404
        assert later.post("/classes/join", {"code": renewed["invite_code"]}).status_code == 200


def test_removed_or_departed_students_lose_access() -> None:
    with world() as make:
        teacher, kicked, leaver = make("TEACHER"), make(), make()
        klass = new_class(teacher)
        enroll(kicked, klass)
        enroll(leaver, klass)
        assert teacher.post(f"/classes/{klass['id']}/members/{kicked.username}/remove").status_code == 204
        assert kicked.get(f"/classes/{klass['id']}").status_code == 404
        assert leaver.post(f"/classes/{klass['id']}/leave").status_code == 204
        assert leaver.get(f"/classes/{klass['id']}").status_code == 404
        # Puede volver con el codigo.
        enroll(leaver, klass)
        assert leaver.get(f"/classes/{klass['id']}").status_code == 200


# ---------------------------------------------------------------------------
# 8.2 Constructor: validacion y versiones
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("patch", "fragment"),
    [
        ({"objectives": []}, "objetivo"),
        ({"initial_fs": [{"path": "/etc/passwd", "type": "file"}]}, "dentro de"),
        ({"initial_fs": [{"path": "a/../../x", "type": "file"}]}, ""),
        ({"objectives": [{"description": "x", "conditions": [{"kind": "command_succeeded", "command": "sudo"}]}]},
         "sudo"),
        ({"objectives": [{"description": "x", "conditions": [{"kind": "magia"}]}]}, "desconocido"),
        ({"base_points": 5000}, ""),
        ({"assistance": {"tutor": "total"}}, "tutor"),
        ({"hints": ["a"] * 6}, "pistas"),
    ],
)
def test_invalid_specs_are_rejected_with_a_readable_message(patch: dict[str, Any], fragment: str) -> None:
    with pytest.raises(SpecError, match=fragment):
        parse_spec({**COMPANY_SPEC, **patch})


def test_spec_creates_missing_parent_folders_and_orders_parents_first() -> None:
    spec = parse_spec({**SIMPLE_SPEC, "initial_fs": [{"path": "a/b/c.txt", "type": "file", "content": "x"}]})
    assert [entry.path for entry in spec.initial_fs] == [f"{HOME}/a", f"{HOME}/a/b", f"{HOME}/a/b/c.txt"]
    assert spec.initial_fs[-1].content == "x" and spec.initial_fs[0].content is None


def test_api_rejects_invalid_specs_with_422() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        response = teacher.post(f"/classes/{klass['id']}/challenges", {"spec": {"title": "Sin objetivos"}})
        assert response.status_code == 422 and code(response) == "invalid_challenge"


def test_drafts_are_hidden_and_students_never_see_the_evaluation_rules() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        draft = new_challenge(teacher, klass["id"], publish=False)
        assert draft["status"] == "draft" and draft["spec"] is not None
        assert student.get(f"/classes/{klass['id']}").json()["challenges"] == []
        assert student.get(f"/classes/{klass['id']}/challenges/{draft['id']}").status_code == 404
        assert start(student, klass["id"], draft["id"]).status_code == 404

        teacher.post(f"/classes/{klass['id']}/challenges/{draft['id']}/publish")
        seen = student.get(f"/classes/{klass['id']}/challenges/{draft['id']}").json()
        assert seen["spec"] is None and seen["versions"] is None
        assert all(objective["conditions"] is None for objective in seen["objectives"])
        assert len(seen["objectives"]) == 4


def test_editing_a_published_challenge_creates_a_new_version() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"])
        cid = challenge["id"]
        assert challenge["version"] == 1 and challenge["published_version"] == 1

        edited = teacher.patch(
            f"/classes/{klass['id']}/challenges/{cid}", {"spec": {**COMPANY_SPEC, "title": "Organiza v2"}}
        ).json()
        assert edited["version"] == 2 and edited["published_version"] == 1
        # El estudiante sigue viendo la version publicada.
        assert student.get(f"/classes/{klass['id']}/challenges/{cid}").json()["title"] == "Organiza la empresa"
        # Editar otra vez el borrador no crea mas versiones.
        again = teacher.patch(
            f"/classes/{klass['id']}/challenges/{cid}", {"spec": {**COMPANY_SPEC, "title": "Organiza v2b"}}
        ).json()
        assert again["version"] == 2

        teacher.post(f"/classes/{klass['id']}/challenges/{cid}/publish")
        assert student.get(f"/classes/{klass['id']}/challenges/{cid}").json()["title"] == "Organiza v2b"
        versions = teacher.get(f"/classes/{klass['id']}/challenges/{cid}").json()["versions"]
        assert [v["version"] for v in versions] == [2, 1]


def test_teacher_preview_runs_the_draft_without_awarding_points() -> None:
    with world() as make:
        teacher = make("TEACHER")
        klass = new_class(teacher)
        draft = new_challenge(teacher, klass["id"], publish=False)
        started = start(teacher, klass["id"], draft["id"], preview=True)
        assert started.status_code == 201 and started.json()["is_preview"] is True
        attempt_id = started.json()["attempt_id"]
        run(teacher, attempt_id, *SOLUTION)
        result = teacher.post(f"/challenge-attempts/{attempt_id}/validate").json()
        assert result["completed"] is True and result["award"] is None
        ranking = teacher.get(f"/classes/{klass['id']}/ranking").json()
        assert ranking["total"] == 0


# ---------------------------------------------------------------------------
# 8.2 Evaluacion automatica, extremo a extremo
# ---------------------------------------------------------------------------
def test_company_challenge_end_to_end() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"])

        started = start(student, klass["id"], challenge["id"])
        assert started.status_code == 201
        attempt = started.json()
        assert attempt["objectives_total"] == 4 and attempt["objectives_completed"] == 0
        attempt_id = attempt["attempt_id"]

        # Resumir devuelve el mismo intento.
        resumed = start(student, klass["id"], challenge["id"])
        assert resumed.status_code == 200 and resumed.json()["attempt_id"] == attempt_id

        # No se valida a medias.
        run(student, attempt_id, "cd empresa", "mkdir archivo")
        partial = student.post(f"/challenge-attempts/{attempt_id}/validate").json()
        assert partial["completed"] is False and partial["attempt"]["objectives_completed"] == 1

        failed = student.post(f"/challenge-attempts/{attempt_id}/execute", {"command": "cat noexiste.txt"}).json()
        assert failed["execution"]["success"] is False

        last = run(student, attempt_id, "mv informe.txt archivo", "cp contrato.txt archivo", "rm temporal.tmp")
        assert last.json()["objectives_completed"] == 4

        result = student.post(f"/challenge-attempts/{attempt_id}/validate").json()
        assert result["completed"] is True
        award = result["award"]
        assert award["base_points"] == 500 and award["autonomy_points"] == 100 and award["total"] == 600
        assert award["first_completion"] is True

        # El entorno del intento queda archivado y no se puede seguir usando.
        closed = student.post(f"/challenge-attempts/{attempt_id}/execute", {"command": "ls"})
        assert closed.status_code == 409 and code(closed) == "attempt_not_active"

        with open_session() as db:
            row = db.get(ChallengeAttempt, attempt_id)
            assert row is not None
            assert row.commands_total == 6 and row.commands_failed == 1
            assert row.failed_commands == {"cat": 1}

        detail = student.get(f"/classes/{klass['id']}").json()
        assert detail["my_points"] == 600 and detail["my_position"] == 1
        assert detail["challenges"][0]["my_state"] == "completed"


def test_other_users_cannot_touch_an_attempt() -> None:
    with world() as make:
        teacher, student, intruder = make("TEACHER"), make(), make()
        klass = new_class(teacher)
        enroll(student, klass)
        enroll(intruder, klass)
        challenge = new_challenge(teacher, klass["id"])
        attempt_id = start(student, klass["id"], challenge["id"]).json()["attempt_id"]
        assert intruder.get(f"/challenge-attempts/{attempt_id}").status_code == 404
        assert intruder.post(f"/challenge-attempts/{attempt_id}/execute", {"command": "ls"}).status_code == 404
        assert intruder.post(f"/challenge-attempts/{attempt_id}/validate").status_code == 404


def test_challenge_environment_is_not_usable_from_the_free_lab() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"])
        env = start(student, klass["id"], challenge["id"]).json()["lab_session_id"]
        response = student.client.post(f"{API}/lab/sessions/{env}/execute", json={"command": "ls"}, headers=student.h)
        assert response.status_code == 409 and code(response) == "mission_environment"


# ---------------------------------------------------------------------------
# Puntos, bonificaciones y limites
# ---------------------------------------------------------------------------
def test_points_are_awarded_only_once_per_challenge() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"])
        first = solve(student, klass["id"], challenge["id"])
        attempt_id = first["attempt"]["attempt_id"]
        # Validar de nuevo devuelve lo mismo sin otorgar mas.
        again = student.post(f"/challenge-attempts/{attempt_id}/validate").json()
        assert again["award"]["total"] == 600
        # Repetir el reto (practica) no suma puntos.
        replay = solve(student, klass["id"], challenge["id"])
        assert replay["award"]["first_completion"] is False and replay["award"]["total"] == 0
        with open_session() as db:
            rows = db.scalars(
                select(ClassPointTransaction).where(ClassPointTransaction.challenge_id == challenge["id"])
            ).all()
        assert sorted(row.reason for row in rows) == ["autonomy_bonus", "challenge_completion"]
        assert sum(row.points for row in rows) == 600


def test_hints_cancel_the_autonomy_bonus_but_not_the_base_points() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"])
        attempt_id = start(student, klass["id"], challenge["id"]).json()["attempt_id"]
        hinted = student.post(f"/challenge-attempts/{attempt_id}/hint").json()
        assert hinted["hints"] == ["Usa mkdir para crear carpetas."] and hinted["hints_total"] == 2
        student.post(f"/challenge-attempts/{attempt_id}/hint")
        capped = student.post(f"/challenge-attempts/{attempt_id}/hint").json()
        assert len(capped["hints"]) == 2
        run(student, attempt_id, *SOLUTION)
        award = student.post(f"/challenge-attempts/{attempt_id}/validate").json()["award"]
        assert award["base_points"] == 500 and award["autonomy_points"] == 0


def test_max_attempts_is_enforced() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"], schedule={"max_attempts": 1})
        attempt_id = start(student, klass["id"], challenge["id"]).json()["attempt_id"]
        assert student.post(f"/challenge-attempts/{attempt_id}/abandon").json()["status"] == "abandoned"
        again = start(student, klass["id"], challenge["id"])
        assert again.status_code == 409 and code(again) == "attempts_exhausted"
        card = student.get(f"/classes/{klass['id']}").json()["challenges"][0]
        assert card["my_state"] == "failed" and card["attempts_used"] == 1


def test_schedule_window_is_enforced() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        now = utc_now()
        upcoming = new_challenge(
            teacher, klass["id"], SIMPLE_SPEC, schedule={"opens_at": (now + timedelta(days=1)).isoformat()}
        )
        closed = new_challenge(
            teacher, klass["id"], SIMPLE_SPEC,
            schedule={"opens_at": (now - timedelta(days=2)).isoformat(), "due_at": (now - timedelta(days=1)).isoformat()},
        )
        for challenge, availability in ((upcoming, "upcoming"), (closed, "closed")):
            assert challenge["availability"] == availability
            response = start(student, klass["id"], challenge["id"])
            assert response.status_code == 409 and code(response) == "challenge_closed"
        bad = teacher.post(
            f"/classes/{klass['id']}/challenges",
            {"spec": SIMPLE_SPEC, "schedule": {"opens_at": now.isoformat(), "due_at": (now - timedelta(hours=1)).isoformat()}},
        )
        assert bad.status_code == 422


def test_time_limit_expires_the_attempt() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"], SIMPLE_SPEC, schedule={"time_limit_minutes": 10})
        started = start(student, klass["id"], challenge["id"]).json()
        assert started["expires_at"] is not None
        with open_session() as db:
            row = db.get(ChallengeAttempt, started["attempt_id"])
            assert row is not None
            row.started_at = utc_now() - timedelta(minutes=11)
            db.commit()
        view = student.get(f"/challenge-attempts/{started['attempt_id']}").json()
        assert view["status"] == "expired" and view["lab_session_id"] is None
        late = student.post(f"/challenge-attempts/{started['attempt_id']}/execute", {"command": "mkdir notas"})
        assert late.status_code == 409


def test_adaptive_bonus_is_experimental_per_class_and_uses_the_model() -> None:
    fake = FakeAdaptivePredictor()
    with world(adaptive=fake) as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        first = new_challenge(teacher, klass["id"], SIMPLE_SPEC)
        # Sin activar: no hay registro adaptativo.
        result = solve(student, klass["id"], first["id"], ["mkdir notas"])
        assert result["award"]["adaptive_status"] is None and result["award"]["adaptive_points"] == 0
        assert fake.calls == []

        teacher.patch(f"/classes/{klass['id']}", {"adaptive_enabled": True})
        second = new_challenge(teacher, klass["id"])
        award = solve(student, klass["id"], second["id"])["award"]
        assert award["adaptive_status"] is not None
        assert len(fake.calls) == 1 and fake.calls[0]["difficulty"] == 4
        with open_session() as db:
            row = db.scalar(
                select(ClassPointTransaction).where(
                    ClassPointTransaction.challenge_id == second["id"],
                    ClassPointTransaction.reason == "adaptive_bonus",
                )
            )
            assert row is not None and row.details["experimental"] is True
            assert row.points == award["adaptive_points"] >= 0


def test_adaptive_bonus_degrades_when_the_model_is_unavailable() -> None:
    with world(adaptive=None) as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        teacher.patch(f"/classes/{klass['id']}", {"adaptive_enabled": True})
        challenge = new_challenge(teacher, klass["id"])
        award = solve(student, klass["id"], challenge["id"])["award"]
        assert award["base_points"] == 500 and award["adaptive_points"] == 0


# ---------------------------------------------------------------------------
# 8.3 Ranking y analitica
# ---------------------------------------------------------------------------
def test_class_ranking_is_separate_from_global_xp() -> None:
    with world() as make:
        teacher, ana, beto, carla = make("TEACHER"), make(label="Ana"), make(label="Beto"), make(label="Carla")
        klass = new_class(teacher)
        for student in (ana, beto, carla):
            enroll(student, klass)
        xp_before = ana.get("/progress/me").json()["xp_total"]
        hard = new_challenge(teacher, klass["id"])
        easy = new_challenge(teacher, klass["id"], SIMPLE_SPEC)
        solve(ana, klass["id"], hard["id"])
        solve(beto, klass["id"], easy["id"], ["mkdir notas"])

        ranking = ana.get(f"/classes/{klass['id']}/ranking").json()
        assert ranking["total"] == 3
        order = [(row["display_name"], row["points"], row["position"]) for row in ranking["items"]]
        assert order == [("Ana", 600, 1), ("Beto", 100, 2), ("Carla", 0, 3)]
        assert [row["is_me"] for row in ranking["items"]] == [True, False, False]
        assert all("email" not in row for row in ranking["items"])
        # Los puntos de clase no tocan la XP global.
        assert ana.get("/progress/me").json()["xp_total"] == xp_before

        # Otra clase tiene su propio ranking.
        other = new_class(teacher, "Otra clase")
        enroll(ana, other)
        assert ana.get(f"/classes/{other['id']}/ranking").json()["items"][0]["points"] == 0


def test_teacher_analytics_summarise_the_class() -> None:
    with world() as make:
        teacher, good, stuck = make("TEACHER"), make(label="Buena"), make(label="Atascada")
        klass = new_class(teacher)
        enroll(good, klass)
        enroll(stuck, klass)
        challenge = new_challenge(teacher, klass["id"])
        solve(good, klass["id"], challenge["id"])
        attempt_id = start(stuck, klass["id"], challenge["id"]).json()["attempt_id"]
        run(stuck, attempt_id, "rm nada.txt", "rm nada.txt", "cd no-existe", "cat x.txt", "mv a b")
        stuck.post(f"/challenge-attempts/{attempt_id}/hint")

        data = teacher.get(f"/classes/{klass['id']}/analytics").json()
        assert data["members"] == 2 and data["challenges_published"] == 1
        assert data["completion_rate"] == pytest.approx(0.5)
        assert data["hints_used"] == 1
        failed = {item["label"]: item["value"] for item in data["top_failed_commands"]}
        assert failed["rm"] == 2 and failed["cd"] == 1
        stats = data["challenges"][0]
        assert stats["students_completed"] == 1 and stats["attempts"] == 2
        students = {row["display_name"]: row for row in data["students"]}
        assert students["Buena"]["points"] == 600 and students["Buena"]["needs_support"] is False
        assert students["Atascada"]["needs_support"] is True
        assert all("email" not in row and "user_id" not in row for row in data["students"])


# ---------------------------------------------------------------------------
# Tutor en los retos
# ---------------------------------------------------------------------------
def _tutor(user: User, env: str) -> Any:
    return user.client.post(
        f"{API}/lab/sessions/{env}/tutor/message", json={"topic": "commands"}, headers=user.h
    )


def test_tutor_off_is_refused_and_conceptual_counts_as_help() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        off = new_challenge(
            teacher, klass["id"], {**SIMPLE_SPEC, "assistance": {"tutor": "off", "autonomy_bonus_pct": 10}}
        )
        env = start(student, klass["id"], off["id"]).json()["lab_session_id"]
        refused = _tutor(student, env)
        assert refused.status_code == 403 and code(refused) == "tutor_disabled"

        conceptual = new_challenge(teacher, klass["id"])
        started = start(student, klass["id"], conceptual["id"]).json()
        assert _tutor(student, started["lab_session_id"]).status_code == 200
        run(student, started["attempt_id"], *SOLUTION)
        award = student.post(f"/challenge-attempts/{started['attempt_id']}/validate").json()["award"]
        assert award["autonomy_points"] == 0
        data = teacher.get(f"/classes/{klass['id']}/analytics").json()
        assert data["tutor_requests"] == 1


def test_tutor_full_mode_answers_in_the_challenge() -> None:
    with world() as make:
        teacher, student = make("TEACHER"), make()
        klass = new_class(teacher)
        enroll(student, klass)
        challenge = new_challenge(teacher, klass["id"], {**SIMPLE_SPEC, "assistance": {"tutor": "full"}})
        env = start(student, klass["id"], challenge["id"]).json()["lab_session_id"]
        assert _tutor(student, env).status_code == 200


def test_builder_meta_lists_the_options() -> None:
    with world() as make:
        teacher = make("TEACHER")
        meta = teacher.get("/classes/meta").json()
        assert "path_exists" in meta["condition_kinds"] and "mkdir" in meta["commands"]
        assert "help" not in meta["commands"] and meta["home"] == HOME
        assert meta["tutor_modes"] == ["full", "conceptual", "off"]
