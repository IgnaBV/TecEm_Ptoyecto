"""Configuracion de la aplicacion (lee backend/.env)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR: Path = Path(__file__).resolve().parents[2]


def resolve_backend_path(value: str | Path) -> Path:
    """Resuelve una ruta relativa respecto a backend/ (igual que DATABASE_URL)."""
    path = Path(value)
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return path.resolve()


class Settings(BaseSettings):
    """Variables de entorno definidas en docs/CONTRACT_PHASE1.md y CONTRACT_PHASE3.md."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "RootQuest"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = "sqlite:///./data/rootquest.db"
    # Fase 5.1: migrar la base al arrancar (copia de seguridad antes de cada migracion).
    DB_AUTO_MIGRATE: bool = True
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # --- Fase 3: modelos de IA (rutas relativas a backend/) ---
    # Raiz del repositorio: se anade a sys.path para poder importar el paquete
    # ``machine_learning`` (ver app/services/ai/ml_path.py).
    ML_PACKAGE_ROOT: str = ".."
    ML_MODELS_DIR: str = "../machine_learning/trained_models"
    ML_REPORTS_DIR: str = "../machine_learning/reports"
    AI_MODELS_ENABLED: bool = True

    # --- Fase 4: laboratorio con terminal simulada (docs/CONTRACT_PHASE4.md §6) ---
    LAB_MAX_COMMAND_LENGTH: int = Field(default=500, ge=1)
    LAB_MAX_PATH_LENGTH: int = Field(default=1024, ge=1)
    LAB_MAX_ARGS: int = Field(default=32, ge=1)
    LAB_MAX_FILE_SIZE: int = Field(default=65536, ge=0)
    # Nodos por sesion sin contar la raiz "/" (el entorno inicial tiene 6).
    LAB_MAX_NODES: int = Field(default=500, ge=6)
    LAB_MAX_DEPTH: int = Field(default=16, ge=3)
    LAB_MAX_HISTORY: int = Field(default=1000, ge=1)
    LAB_MAX_SESSIONS: int = Field(default=1000, ge=1)
    LAB_SESSION_TTL_DAYS: int = Field(default=30, ge=1)

    # --- Fase 5.1: autenticacion (docs/CONTRACT_PHASE5_1.md §5) ---
    AUTH_COOKIE_NAME: str = "rq_session"
    AUTH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    # None = automatico: Secure solo en produccion.
    AUTH_COOKIE_SECURE: bool | None = None
    AUTH_SESSION_TTL_HOURS: int = Field(default=168, ge=1)
    AUTH_MAX_SESSIONS_PER_USER: int = Field(default=10, ge=1)
    AUTH_LOGIN_RATE_LIMIT_PER_MINUTE: int = Field(default=5, ge=1)
    AUTH_REGISTER_RATE_LIMIT_PER_HOUR: int = Field(default=10, ge=1)

    # --- Fase 6: misiones (docs/CONTRACT_PHASE6.md §10.3) ---
    # Caducidad de un intento sin actividad (pasa a 'expired').
    MISSION_ATTEMPT_TTL_HOURS: int = Field(default=72, ge=1)
    # Inicios de intento por usuario y hora (en memoria, como el tutor).
    MISSION_START_RATE_LIMIT_PER_HOUR: int = Field(default=30, ge=1)

    # --- Fase 5: tutor contextual (docs/CONTRACT_PHASE5.md §2 y §9) ---
    # Igual que el limite invalid_input del modelo educativo.
    TUTOR_MAX_MESSAGE_LENGTH: int = Field(default=300, ge=1)
    # Peticiones (message + explain-error) por sesion y por minuto.
    TUTOR_RATE_LIMIT_PER_MINUTE: int = Field(default=20, ge=1)
    # Entradas del directorio actual y ultimas ejecuciones que consulta el tutor.
    TUTOR_CONTEXT_MAX_ENTRIES: int = Field(default=50, ge=1)
    TUTOR_CONTEXT_HISTORY: int = Field(default=5, ge=1)

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _no_wildcard_with_credentials(cls, value: list[str]) -> list[str]:
        # Con allow_credentials=True, Starlette refleja cualquier Origin si hay "*".
        if "*" in value:
            raise ValueError("CORS_ORIGINS no admite '*': el backend envía cookies de sesión.")
        return value

    @property
    def auth_cookie_secure(self) -> bool:
        if self.AUTH_COOKIE_SECURE is None:
            return self.ENVIRONMENT == "production"
        return self.AUTH_COOKIE_SECURE

    @property
    def ml_package_root_path(self) -> Path:
        return resolve_backend_path(self.ML_PACKAGE_ROOT)

    @property
    def ml_models_path(self) -> Path:
        return resolve_backend_path(self.ML_MODELS_DIR)

    @property
    def ml_reports_path(self) -> Path:
        return resolve_backend_path(self.ML_REPORTS_DIR)


@lru_cache
def get_settings() -> Settings:
    """Devuelve la instancia de configuracion (cacheada)."""
    return Settings()
