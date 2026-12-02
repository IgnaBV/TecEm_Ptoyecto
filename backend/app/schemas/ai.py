"""Esquemas de los endpoints de IA (docs/CONTRACT_PHASE3.md §3, §6 y §7).

Los rangos del modelo adaptativo coinciden con
``machine_learning/adaptive_model/generate_dataset.py`` (usados por
``preprocessing.SCHEMA``):

- RANKING_RANGE = ACCURACY_RANGE = PROGRESS_RANGE = (0.0, 1.0)
- MISSIONS_RANGE = (0, TOTAL_MISSIONS) con TOTAL_MISSIONS = 40
- current_streak en [0, TOTAL_MISSIONS] y <= missions_completed
- AVG_ATTEMPTS_RANGE = (1.0, 10.0)
- TIME_RANGE_SECONDS = (30.0, 1800.0)
- DIFFICULTY_RANGE = (1, 5)
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TOTAL_MISSIONS = 40
TEXT_MAX_LENGTH = 500

AbstentionReason = Literal[
    "empty_input", "invalid_input", "out_of_scope", "low_confidence", "ambiguous"
]


# ---------------------------------------------------------------------------
# Modelo educativo
# ---------------------------------------------------------------------------
class EducationalPredictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={"examples": [{"text": "Quiero crear una carpeta"}]},
    )

    text: str = Field(
        max_length=TEXT_MAX_LENGTH,
        description="Frase del estudiante (0-500 caracteres). '' devuelve una abstencion empty_input.",
    )


class EducationalCandidate(BaseModel):
    intent: str
    command: str
    probability: float


class EducationalPredictResponse(BaseModel):
    text: str
    accepted: bool
    abstention_reason: AbstentionReason | None
    intent: str | None
    command: str | None
    confidence: float | None
    explanation: str | None
    syntax: str | None
    example: str | None
    message: str
    candidates: list[EducationalCandidate]


# ---------------------------------------------------------------------------
# Modelo adaptativo
# ---------------------------------------------------------------------------
class AdaptivePredictRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        allow_inf_nan=False,
        json_schema_extra={
            "examples": [
                {
                    "ranking_percentile": 0.35,
                    "missions_completed": 12,
                    "accuracy": 0.78,
                    "average_attempts": 2.4,
                    "average_time_seconds": 420.0,
                    "current_streak": 3,
                    "difficulty": 3,
                    "progress_rate": 0.3,
                }
            ]
        },
    )

    ranking_percentile: float | None = Field(
        default=None, ge=0.0, le=1.0,
        description="Opcional. Obligatorio solo si el modelo cargado lo usa (si no, se ignora).",
    )
    missions_completed: int = Field(ge=0, le=TOTAL_MISSIONS)
    accuracy: float = Field(ge=0.0, le=1.0)
    average_attempts: float = Field(ge=1.0, le=10.0)
    average_time_seconds: float = Field(ge=30.0, le=1800.0)
    current_streak: int = Field(ge=0, le=TOTAL_MISSIONS)
    difficulty: int = Field(ge=1, le=5)
    progress_rate: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _streak_not_above_missions(self) -> "AdaptivePredictRequest":
        if self.current_streak > self.missions_completed:
            raise ValueError("current_streak no puede ser mayor que missions_completed")
        return self


class AdaptivePredictResponse(BaseModel):
    predicted_attempts: float
    raw_prediction: float
    clipped: bool
    model: str
    model_version: str
    features_used: list[str]
    ignored_features: list[str]
    trained_on_synthetic_data: bool


# ---------------------------------------------------------------------------
# Estado y metricas
# ---------------------------------------------------------------------------
class AIModelStatus(BaseModel):
    available: bool
    status: Literal["loaded", "not_found", "error"]
    version: str | None
    algorithm: str | None
    trained_at: str | None
    error: str | None = Field(description="Codigo corto, sin rutas ni trazas.")


class AIModelsStatus(BaseModel):
    educational: AIModelStatus
    adaptive: AIModelStatus


class AIStatusResponse(BaseModel):
    models: AIModelsStatus


class AIReport(BaseModel):
    available: bool
    report: dict[str, Any] | None


class AIMetricsResponse(BaseModel):
    educational: AIReport
    adaptive: AIReport


# ---------------------------------------------------------------------------
# Laboratorio IA (Fase 8)
# ---------------------------------------------------------------------------
class AIDatasetsResponse(BaseModel):
    """Resumen agregado de los datasets (sin filas ni frases)."""

    educational: dict[str, Any] | None
    adaptive: dict[str, Any] | None


class FeatureDistributionOut(BaseModel):
    name: str
    minimum: float
    p01: float
    p25: float
    median: float
    p75: float
    p99: float
    maximum: float
    mean: float


class RealDataCompatibilityOut(BaseModel):
    students: int
    students_with_history: int
    out_of_distribution: dict[str, int]
    feature_status: dict[str, str]
    harmonization: list[str]


class AdaptiveInsightsResponse(BaseModel):
    feature_importance: dict[str, float]
    importance_method: str
    training_distribution: list[FeatureDistributionOut]
    compatibility: RealDataCompatibilityOut
