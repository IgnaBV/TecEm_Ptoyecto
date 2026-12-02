"""Utilidades de los tests de misiones (Fase 6): soluciones del catalogo, shell de mision y HTTP.

Las soluciones son orden de ejecucion razonables que cumplen los objetivos de cada mision
sin errores. Se usan en los tests de evaluador, de ciclo de vida y de API.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import session as db_session
from app.database.init_db import init_db
from app.models.lab import LabSession
from app.models.mission import MissionAttempt
from app.services.lab import engine, session_service
from app.services.lab.limits import LabLimits
from app.services.missions.catalog import MissionSpec, get_mission
from app.services.missions.environment import build_mission_filesystem
from app.services.missions.evaluator import EvaluationSnapshot, load_snapshot
from tests.progress_support import make_user

API = "/api/v1"
MISSIONS_API = f"{API}/missions"
PASSWORD = "frase de paso segura 2026"

# Una solucion por mision (la primera de cada caso cumple los objetivos; m06 tiene dos).
SOLUTIONS: dict[str, tuple[str, ...]] = {
    "m01-primera-terminal": ("pwd", "help"),
    "m02-explorador": ("ls", "ls documentos"),
    "m03-navegacion": ("cd documentos/trabajos", "cd ~"),
    "m04-lectura": ("cat pista.txt", "cat documentos/mensaje.txt"),
    "m05-construye": ("mkdir fotos", "mkdir musica", "mkdir fotos/viajes"),
    "m06-primeros-archivos": ("mkdir proyectos", "cd proyectos", "touch notas.txt"),
    "m07-copias": ("cp informe.txt respaldos",),
    "m08-organizacion": ("mv foto1.jpg imagenes", "mv borrador.txt final.txt"),
    "m09-limpieza": ("rm temporal/basura1.tmp", "rm temporal/basura2.tmp"),
    "m10-navegacion-avanzada": (
        "cd /home/estudiante/proyectos/2026/redes",
        "cd ..",
        "cd /home/estudiante/documentos",
    ),
    "m11-proyecto": (
        "mkdir proyecto_final",
        "mkdir proyecto_final/src",
        "mkdir proyecto_final/docs",
        "touch proyecto_final/src/main.txt",
        "cp plantilla.txt proyecto_final/docs",
        "mv notas.txt proyecto_final/docs",
    ),
    "m12-desafio-final": (
        "mv descargas/reporte.txt documentos",
        "mkdir respaldo",
        "cp documentos/reporte.txt respaldo",
        "mkdir imagenes",
        "mv descargas/foto.jpg imagenes",
        "rm descargas/temp.tmp",
        "rm descargas/cache.tmp",
        "cd ~",
    ),
}

ALL_MISSION_IDS: tuple[str, ...] = tuple(SOLUTIONS)


def limits() -> LabLimits:
    return LabLimits.from_settings(get_settings())


class MissionShell:
    """Entorno de una mision manejado directamente con el motor (sin HTTP).

    Crea un usuario y un entorno ``kind='mission'`` con el constructor de la mision. Es el
    mismo camino que usa el ciclo de vida, pero sin intento asociado.
    """

    def __init__(self, mission_id: str) -> None:
        init_db()
        self.spec: MissionSpec = get_mission(mission_id)  # type: ignore[assignment]
        self.limits = limits()
        self.db: Session = db_session.SessionLocal()
        user = make_user(self.db)
        lab_session = session_service.create_environment(
            self.db,
            self.limits,
            user_id=user.id,
            kind="mission",
            builder=build_mission_filesystem(self.spec),
        )
        self.db.commit()
        self.user_id = user.id
        self.session_id = lab_session.id

    def run(self, command: str) -> Any:
        return engine.execute(self.db, self.session_id, command, self.limits)

    def play(self, *commands: str) -> None:
        for command in commands:
            outcome = self.run(command)
            assert outcome.exit_code == 0, (command, outcome.stderr)

    def snapshot(self) -> EvaluationSnapshot:
        self.db.expire_all()
        lab_session = self.db.get(LabSession, self.session_id)
        assert lab_session is not None
        return load_snapshot(self.db, lab_session, self.limits)

    def close(self) -> None:
        self.db.close()


def register(client: TestClient, label: str = "Alumno de misiones") -> dict[str, Any]:
    tag = uuid.uuid4().hex[:10]
    response = client.post(
        f"{API}/auth/register",
        json={
            "display_name": label,
            "username": f"mision{tag}",
            "email": f"mision{tag}@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def csrf(auth: dict[str, Any]) -> dict[str, str]:
    return {"X-CSRF-Token": auth["csrf_token"]}


def error_code(response: Any) -> str:
    return response.json()["detail"]["code"]


def start(client: TestClient, auth: dict[str, Any], mission_id: str) -> Any:
    return client.post(f"{MISSIONS_API}/{mission_id}/start", headers=csrf(auth))


def execute(client: TestClient, auth: dict[str, Any], attempt_id: str, command: str) -> Any:
    return client.post(
        f"{MISSIONS_API}/attempts/{attempt_id}/execute",
        json={"command": command},
        headers=csrf(auth),
    )


def validate(client: TestClient, auth: dict[str, Any], attempt_id: str) -> Any:
    return client.post(f"{MISSIONS_API}/attempts/{attempt_id}/validate", headers=csrf(auth))


def solve(client: TestClient, auth: dict[str, Any], mission_id: str) -> dict[str, Any]:
    """Start -> execute de la solucion -> validate. Devuelve el JSON de la validacion."""
    started = start(client, auth, mission_id)
    assert started.status_code in (200, 201), started.text
    attempt_id = started.json()["attempt_id"]
    for command in SOLUTIONS[mission_id]:
        result = execute(client, auth, attempt_id, command)
        assert result.status_code == 200, result.text
    validated = validate(client, auth, attempt_id)
    assert validated.status_code == 200, validated.text
    return validated.json()


def attempt_row(attempt_id: str) -> MissionAttempt | None:
    with db_session.SessionLocal() as db:
        row = db.get(MissionAttempt, attempt_id)
        if row is None:
            return None
        db.expunge(row)
        return row


def set_attempt_times(attempt_id: str, **values: Any) -> None:
    """Ajusta fechas de un intento directamente en la base (p. ej. para simular dias distintos)."""
    with db_session.SessionLocal() as db:
        row = db.get(MissionAttempt, attempt_id)
        assert row is not None
        for name, value in values.items():
            setattr(row, name, value)
        db.commit()


def open_session() -> Session:
    init_db()
    return db_session.SessionLocal()
