# Contrato compartido — Fase 1 (frontend ↔ backend)

Fuente única de verdad para los agentes que construyen la Fase 1.

## Puertos
- Frontend (Vite): http://localhost:5173
- Backend (Uvicorn): http://localhost:8000
- Swagger: http://localhost:8000/docs
- Prefijo API: `/api/v1`

## GET /api/v1/health

Respuesta 200 cuando el backend y SQLite responden; 503 si la base de datos falla (mismo cuerpo, `status: "degraded"`).

```json
{
  "status": "ok",
  "app": "RootQuest",
  "version": "0.1.0",
  "environment": "development",
  "database": { "status": "ok", "engine": "sqlite" },
  "timestamp": "2026-12-01T12:00:00Z"
}
```

- `status`: `"ok" | "degraded"`
- `database.status`: `"ok" | "error"`
- `timestamp`: ISO 8601 UTC

## Variables de entorno

Backend (`backend/.env`, prefijo `ROOTQUEST_` no requerido):
- `APP_NAME=RootQuest`
- `APP_VERSION=0.1.0`
- `ENVIRONMENT=development`
- `DATABASE_URL=sqlite:///./data/rootquest.db` (relativo a `backend/`)
- `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`

Frontend (`frontend/.env`):
- `VITE_API_BASE_URL=http://localhost:8000/api/v1`

## Comandos de ejecución (Windows / PowerShell)
- Backend: `cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`
- Frontend: `cd frontend; npm run dev`
- Tests backend: `cd backend; .\.venv\Scripts\python.exe -m pytest`
- Frontend checks: `npm run typecheck`, `npm run build`, `npm run test`

## Rutas del frontend
| Ruta | Sección |
|---|---|
| `/` | Inicio |
| `/laboratorio` | Laboratorio |
| `/misiones` | Misiones |
| `/ranking` | Ranking |
| `/progreso` | Mi progreso |
| `/laboratorio-ia` | Laboratorio IA |
| `*` | 404 |
