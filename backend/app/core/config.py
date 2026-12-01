"""Configuracion de la aplicacion (lee backend/.env)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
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

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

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
