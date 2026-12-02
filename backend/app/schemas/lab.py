"""Esquemas del laboratorio (docs/CONTRACT_PHASE4.md §8).

Las entradas son ``extra="forbid"`` y estrictas. La longitud maxima de
``command`` depende de ``LAB_MAX_COMMAND_LENGTH`` y la valida el endpoint
(responde el mismo 422 estandar de FastAPI).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ExecutionStatus = Literal[
    "success", "syntax_error", "unsupported", "unknown_command", "invalid_operation", "empty"
]


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------
class LabExecuteRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={"examples": [{"command": "mkdir proyectos"}]},
    )

    command: str = Field(description="Orden a ejecutar en la terminal simulada (máx. LAB_MAX_COMMAND_LENGTH).")


class LabResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    confirm: Literal[True] = Field(description="Debe ser true para reiniciar el laboratorio.")


# ---------------------------------------------------------------------------
# Sesiones
# ---------------------------------------------------------------------------
# Tipo de entorno (docs/CONTRACT_PHASE6.md §1): invitado, laboratorio personal o entorno de mision.
LabEnvironment = Literal["guest", "personal", "mission"]


class LabLimitsInfo(BaseModel):
    max_command_length: int
    max_nodes: int
    max_depth: int
    max_history: int
    max_file_size: int


class LabSessionCreated(BaseModel):
    session_id: str
    token: str
    current_directory: str
    prompt_path: str
    home_directory: str
    created_at: datetime
    last_activity_at: datetime
    environment: LabEnvironment
    personal: bool


class LabSessionState(BaseModel):
    session_id: str
    current_directory: str
    prompt_path: str
    home_directory: str
    created_at: datetime
    last_activity_at: datetime
    node_count: int
    history_count: int
    environment: LabEnvironment
    personal: bool
    limits: LabLimitsInfo


# ---------------------------------------------------------------------------
# Ejecucion
# ---------------------------------------------------------------------------
class LabParsedCommand(BaseModel):
    name: str
    args: list[str]


class LabExecuteResponse(BaseModel):
    execution_id: str | None
    success: bool
    command: str
    parsed: LabParsedCommand | None
    status: ExecutionStatus
    stdout: str
    stderr: str
    exit_code: int
    current_directory: str
    prompt_path: str
    previous_directory: str
    filesystem_changed: bool
    clear_terminal: bool
    duration_ms: float
    created_at: datetime


# ---------------------------------------------------------------------------
# Sistema de archivos
# ---------------------------------------------------------------------------
class LabFsNode(BaseModel):
    name: str
    path: str
    type: Literal["file", "directory"]
    size: int
    created_at: datetime
    modified_at: datetime
    children: list[LabFsNode] | None


class LabFilesystemResponse(BaseModel):
    current_directory: str
    root: LabFsNode


# ---------------------------------------------------------------------------
# Historial
# ---------------------------------------------------------------------------
class LabExecutionRecord(BaseModel):
    execution_id: str
    seq: int
    raw_input: str
    command: str | None
    args: list[str]
    cwd_before: str
    cwd_after: str
    stdout: str
    stderr: str
    exit_code: int
    status: ExecutionStatus
    filesystem_changed: bool
    duration_ms: float
    created_at: datetime


class LabHistoryResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[LabExecutionRecord]


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------
class LabCommandInfo(BaseModel):
    name: str
    summary: str
    usage: str
    examples: list[str]
    notes: list[str]
    related_intent: str | None


class LabCommandsResponse(BaseModel):
    commands: list[LabCommandInfo]


class LabErrorDetail(BaseModel):
    code: str
    message: str


class LabErrorResponse(BaseModel):
    detail: LabErrorDetail
