"""Esquemas del tutor contextual de la Fase 5 (docs/CONTRACT_PHASE5.md §3).

Las respuestas NUNCA incluyen probabilidades ni confianza: el estudiante no las ve.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

TutorTopic = Literal["commands", "navigation", "create"]
TutorStatus = Literal["answered", "clarification_required", "out_of_scope", "model_unavailable"]
TutorResponseType = Literal[
    "command_recommendation",
    "generic_example",
    "clarification",
    "error_explanation",
    "no_error",
    "abstention",
    "unsupported_command",
    "quick_help",
    "mission_guidance",
    "solution_guidance",
    "assistance_confirmation",
]
TutorSource = Literal["model", "rules"]
TutorAssistance = Literal["conceptual", "contextual", "solution_request"]

EXECUTION_ID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
ExecutionId = Annotated[str, StringConstraints(pattern=EXECUTION_ID_PATTERN)]

# Cota de seguridad del cuerpo. El limite de negocio es TUTOR_MAX_MESSAGE_LENGTH
# (comprobado en el endpoint, con el mismo formato 422 que el laboratorio).
MESSAGE_HARD_MAX_LENGTH = 2000
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


class TutorMessageRequest(BaseModel):
    """Exactamente uno de ``message`` (texto libre) o ``topic`` (ayuda rapida)."""

    model_config = ConfigDict(extra="forbid")

    message: str | None = Field(default=None, max_length=MESSAGE_HARD_MAX_LENGTH)
    topic: TutorTopic | None = None
    # Solo en misiones: confirma una ayuda que revela la solucion (docs/CONTRACT_PHASE6_1.md §3.5).
    accept_assistance: bool = False

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("El mensaje no puede estar vacío.")
        if _CONTROL_CHARS.search(stripped):
            raise ValueError("El mensaje no admite caracteres de control.")
        return stripped

    @model_validator(mode="after")
    def _exactly_one(self) -> TutorMessageRequest:
        if (self.message is None) == (self.topic is None):
            raise ValueError("Envía exactamente uno de los campos: message o topic.")
        return self


class TutorExplainErrorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_id: ExecutionId | None = None
    # Solo en misiones: pide la orientacion sobre el objetivo relacionado (docs/CONTRACT_PHASE6_1.md §4).
    accept_assistance: bool = False


class TutorDiagnosis(BaseModel):
    kind: str
    execution_id: str | None
    raw_input: str
    status: str
    exit_code: int
    stderr: str = Field(max_length=300)


class TutorResponse(BaseModel):
    status: TutorStatus
    response_type: TutorResponseType
    source: TutorSource
    intent: str | None = None
    title: str
    message: str
    explanation: str | None = None
    command: str | None = None
    syntax: str | None = None
    example: str | None = None
    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_parameters: list[str] = Field(default_factory=list)
    candidates: list[str] = Field(default_factory=list)
    can_insert: bool = False
    context_used: bool = False
    diagnosis: TutorDiagnosis | None = None
    # Solo en misiones (None en el laboratorio libre; docs/CONTRACT_PHASE6_1.md §3.6).
    assistance: TutorAssistance | None = None
    autonomy_affected: bool = False
    # Orientacion sobre un objetivo de la mision (docs/CONTRACT_PHASE6_1.md §2).
    objective_key: str | None = None
    objective_description: str | None = None
    assistance_level: int | None = Field(default=None, ge=1, le=3)
    # Ofrece la orientacion tras un error relacionado con un objetivo pendiente (§4).
    assistance_offer: bool = False


class TutorSuggestion(BaseModel):
    id: str
    label: str
    action: Literal["explain_error", "topic"]
    topic: TutorTopic | None = None
    execution_id: str | None = None


class TutorLastError(BaseModel):
    execution_id: str
    raw_input: str
    exit_code: int


class TutorSuggestionsResponse(BaseModel):
    model_available: bool
    model_version: str | None
    current_directory: str
    last_error: TutorLastError | None
    suggestions: list[TutorSuggestion]
