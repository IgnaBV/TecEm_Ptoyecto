"""Punto de entrada de la API RootQuest."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import validation_exception_handler
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.database.init_db import init_db
from app.services.ai.registry import load_registry

API_V1_PREFIX = "/api/v1"

# Fase 9: cabeceras de seguridad comunes a todas las respuestas de la API (solo JSON).
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    init_db()
    # Carga unica de los modelos de IA; nunca lanza (los fallos quedan en el estado).
    application.state.ai_registry = load_registry(get_settings())
    yield


def create_app() -> FastAPI:
    """Crea y configura la aplicacion FastAPI."""
    settings = get_settings()
    application = FastAPI(
        title="RootQuest API",
        version=settings.APP_VERSION,
        docs_url="/docs",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-Lab-Token", "X-CSRF-Token"],
    )

    @application.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        # La API no debe cachearse en proxies (respuestas con datos del estudiante).
        if request.url.path.startswith(API_V1_PREFIX):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.include_router(api_router, prefix=API_V1_PREFIX)
    return application


app = create_app()
