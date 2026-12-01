# RootQuest

Plataforma web educativa para aprender **Sistemas Operativos** (Linux) mediante práctica guiada e **inteligencia artificial**.

El estudiante practica en una **terminal Linux virtual** y un **explorador de archivos virtual** (ambos simulados: nunca se ejecutan comandos en el sistema operativo real), completa **misiones**, acumula **puntos, XP, niveles y logros**, compite en un **ranking** y explora un **panel de estadísticas** de los modelos de IA:

- **Motor educativo**: NLP + TF-IDF + Logistic Regression para interpretar instrucciones en lenguaje natural y recomendar comandos Linux.
- **Motor adaptativo**: Gradient Boosting Regressor para personalizar las recompensas.

> Fase actual: **Fase 1 — Inicialización**. Las funcionalidades de terminal, misiones, IA y gamificación llegan en fases posteriores (ver [docs/roadmap.md](docs/roadmap.md)).

## Inicio rápido (entorno local, Windows)

Sí, el proyecto se puede ejecutar en local. Abre PowerShell en la carpeta raíz del proyecto (`C:\TecEm_Ptoyecto`) y sigue estos pasos.

**1. Instalar.** Solo hace falta la primera vez o cuando cambien las dependencias:

```powershell
.\scripts\setup.ps1
```

**2. Arrancar.** El script abre dos ventanas de PowerShell, una para el backend y otra para el frontend:

```powershell
.\scripts\start-dev.ps1
```

**3. Abrir** http://localhost:5173 en el navegador. La página de Inicio debe mostrar **"En línea"** en la cabecera y en la ventana `health.exe`. Si muestra "Sin conexión", el backend no está corriendo: revisa su ventana.

**4. Detener.** Pulsa `Ctrl + C` en cada una de las dos ventanas o ciérralas.

> Si PowerShell responde *"la ejecución de scripts está deshabilitada"*, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (ver [Requisitos](#requisitos)), o lanza el script así: `powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1`.

### Solución de problemas

| Síntoma | Causa probable | Solución |
|---|---|---|
| `ERROR: no existe backend\.venv` o `ERROR: faltan dependencias en frontend\node_modules` | No se ejecutó la instalación | Ejecuta `.\scripts\setup.ps1` |
| `Port 5173 is already in use` | Ya hay otra instancia del frontend abierta | Cierra la otra ventana, o busca el proceso con `Get-NetTCPConnection -LocalPort 5173` |
| El backend no arranca: `address already in use` (puerto 8000) | Ya hay otro backend corriendo | Ciérralo, o busca el proceso con `Get-NetTCPConnection -LocalPort 8000` |
| La web muestra "Sin conexión" | El backend está detenido o `frontend\.env` apunta a otra URL | Arranca el backend y comprueba que `VITE_API_BASE_URL=http://localhost:8000/api/v1` |
| `python` o `node` no se reconocen | No están instalados o no están en el PATH | Instala Python 3.12+ y Node.js 20+ y vuelve a abrir PowerShell |
| `Invoke-RestMethod http://localhost:8000/...` tarda unos 2 s en PowerShell | PowerShell prueba IPv6 antes de IPv4; no afecta al navegador | Usa `http://127.0.0.1:8000/...` desde PowerShell |

## Stack

| Capa | Tecnologías |
|---|---|
| Frontend | React, Vite, TypeScript, Tailwind CSS, React Router, Lucide (Xterm.js y Recharts en fases posteriores) |
| Backend | Python, FastAPI, Uvicorn, SQLAlchemy, Pydantic, SQLite |
| IA (fases posteriores) | scikit-learn, pandas, numpy, joblib — entrenamiento local, sin servicios externos de IA |
| Arquitectura | Cliente-servidor, backend monolítico modular, monorepo |

## Requisitos

- **Node.js ≥ 20** (con npm). El entorno local de referencia usa Node 24.
- **Python 3.12+**. El entorno local de referencia usa Python 3.14.
- Windows con PowerShell 5.1 o superior (los scripts de `scripts/` son compatibles con Windows PowerShell 5.1).

Si PowerShell bloquea la ejecución de scripts, habilítala para el usuario actual:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Instalación

### Con script

```powershell
.\scripts\setup.ps1
```

El script verifica `python`/`node`, crea `backend\.venv` si falta, instala `backend\requirements-dev.txt`, ejecuta `npm install` en `frontend\` y copia `.env.example` → `.env` en backend y frontend (solo si `.env` no existe).

### Pasos manuales equivalentes

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
cd ..

# Frontend
cd frontend
npm install
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
cd ..
```

### Variables de entorno

Backend (`backend/.env`):

```env
APP_NAME=RootQuest
APP_VERSION=0.1.0
ENVIRONMENT=development
DATABASE_URL=sqlite:///./data/rootquest.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Frontend (`frontend/.env`):

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Los archivos `.env` no se versionan; solo las plantillas `.env.example`.

## Ejecución

### Con scripts

```powershell
.\scripts\start-dev.ps1        # abre backend y frontend en dos ventanas
.\scripts\start-backend.ps1    # solo backend
.\scripts\start-frontend.ps1   # solo frontend
```

### Comandos manuales

```powershell
# Terminal 1 — Backend
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend; npm run dev
```

### URLs

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend (API) | http://localhost:8000 |
| Swagger (documentación interactiva) | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/v1/health |

Para comprobar el backend desde PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

## Pruebas

```powershell
.\scripts\test.ps1
```

Ejecuta pytest del backend y `npm run typecheck`, `npm run test` y `npm run build` del frontend; termina con código distinto de 0 si alguna verificación falla.

Manualmente:

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest
cd ..\frontend; npm run typecheck; npm run test; npm run build
```

## Estructura

```text
rootquest/ (raíz del repositorio)
├── backend/            API FastAPI (api, core, database, models, schemas, services) + tests
├── frontend/           SPA React + Vite (components, layouts, pages, services, hooks, types, config)
├── machine_learning/   Motores de IA: educational_model, adaptive_model, trained_models (fase posterior)
├── scripts/            setup.ps1, start-backend.ps1, start-frontend.ps1, start-dev.ps1, test.ps1
└── docs/               Arquitectura, roadmap y contrato de la Fase 1
```

## Documentación

- [Arquitectura](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Contrato de la Fase 1](docs/CONTRACT_PHASE1.md)
- [Machine Learning](machine_learning/README.md)

## Estado de la Fase 1

**Completada y verificada (2026-12-01).**

| Verificación | Resultado |
|---|---|
| Backend `pytest` | 5/5 pasan |
| Frontend `npm run typecheck` | Sin errores |
| Frontend `npm run lint` (oxlint) | 0 avisos, 0 errores |
| Frontend `npm run test` (Vitest) | 28/28 pasan |
| Frontend `npm run build` | Compila correctamente |
| `GET /api/v1/health` | 200, `status: ok`, SQLite `ok` |
| Swagger `/docs` | 200 |
| Integración real en navegador | Inicio muestra "En línea" con datos reales del backend; con backend detenido muestra "Sin conexión" y "Reintentar" recupera el estado |
| Rutas | Las 6 secciones y la página 404 funcionan; sidebar responsive (drawer en móvil) |

Pendiente para fases posteriores: todo lo descrito en [docs/roadmap.md](docs/roadmap.md). Las páginas distintas de Inicio son provisionales.
