# RootQuest

Plataforma web educativa para aprender **Sistemas Operativos** (Linux) mediante práctica guiada e **inteligencia artificial**.

El estudiante practica en una **terminal Linux virtual** y un **explorador de archivos virtual** (ambos simulados: nunca se ejecutan comandos en el sistema operativo real), completa **misiones**, acumula **puntos, XP, niveles y logros**, compite en un **ranking** y explora un **panel de estadísticas** de los modelos de IA:

- **Motor educativo**: NLP + TF-IDF + Logistic Regression para interpretar instrucciones en lenguaje natural y recomendar comandos Linux.
- **Motor adaptativo**: Gradient Boosting Regressor que predice la dificultad de aprendizaje (intentos en la siguiente misión); un servicio independiente del backend usará esa predicción para personalizar las recompensas.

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

El script verifica `python`/`node`, crea `backend\.venv` si falta, instala `backend\requirements-dev.txt` (que incluye las dependencias de Machine Learning de `machine_learning\requirements.txt`), ejecuta `npm install` en `frontend\` y copia `.env.example` → `.env` en backend y frontend (solo si `.env` no existe).

### Comandos manuales para inicio de app por terminal

```powershell
# Terminal 1 — Backend
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend; npm run dev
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

Con ambos en marcha, abre **http://localhost:5173**. La página de Inicio debe mostrar "En línea". Para detener los servidores, pulsa `Ctrl + C` en cada ventana.

| Servicio | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API / Swagger | http://localhost:8000 · http://localhost:8000/docs |
| Health check | http://localhost:8000/api/v1/health |

## Pruebas

```powershell
.\scripts\test.ps1
```

Ejecuta pytest del backend, pytest de `machine_learning` y `npm run typecheck`, `npm run test` y `npm run build` del frontend; termina con código distinto de 0 si alguna verificación falla.

Manualmente (desde la raíz):

```powershell
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests -q
cd backend; .\.venv\Scripts\python.exe -m pytest
cd ..\frontend; npm run typecheck; npm run test; npm run build
```

## Estructura

```text
rootquest/ (raíz del repositorio)
├── backend/            API FastAPI (api, core, database, models, schemas, services) + tests
├── frontend/           SPA React + Vite (components, layouts, pages, services, hooks, types, config)
├── machine_learning/   Paquete de IA: common, educational_model, adaptive_model, reports, tests, trained_models
├── scripts/            setup.ps1, start-backend.ps1, start-frontend.ps1, start-dev.ps1, test.ps1
└── docs/               Arquitectura, roadmap, contrato de la Fase 1 y guía visual (docs/design)
```

## Documentación

- [Arquitectura](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Contrato de la Fase 1](docs/CONTRACT_PHASE1.md)
- [Machine Learning](machine_learning/README.md): [motor educativo](machine_learning/educational_model/README.md) y [motor adaptativo](machine_learning/adaptive_model/README.md)
- [Guía visual](docs/design/visual-guide.md)

## Datasets de Machine Learning (Fase 2)

Comandos para regenerar y procesar los datasets. Se ejecutan **desde la raíz** del repositorio, como módulos:

```powershell
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.build_dataset
```
```powershell
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.preprocessing
```
```powershell
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.generate_dataset
```
```powershell
backend\.venv\Scripts\python.exe -m machine_learning.adaptive_model.preprocessing
```

Los resultados se escriben en `machine_learning/*/data/processed/` y los reportes de calidad en `machine_learning/reports/`. El dataset del motor adaptativo es **100 % sintético**.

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

## Estado de la Fase 2: datasets y preprocesamiento

**Completada y verificada (2026-12-01). No se ha entrenado ningún modelo.**

| Dataset | Registros | Train / Test | Objetivo |
|---|---|---|---|
| Educativo (`commands.csv`) | 240 (24 por cada uno de los 10 intents; 120 `manual` + 120 `synthetic_variation`) | 192 / 48, 0 grupos compartidos | `intent` |
| Adaptativo (`student_performance.csv`, **sintético**) | 767 de 80 estudiantes | 620 (64 est.) / 147 (16 est.), 0 estudiantes compartidos | `next_mission_attempts` (1–10) |

| Verificación | Resultado |
|---|---|
| Machine Learning `pytest` | 72/72 pasan (incluye la preparación de `StratifiedGroupKFold`/`GroupKFold` con 5 particiones) |
| Regeneración de datasets | Determinista: CSV y reportes idénticos byte a byte al regenerarlos |
| Revisión final | Variantes ortográficas corregidas en el dataset educativo, 0 frases casi idénticas entre train y test, selección TF-IDF solo con train; `pip check` sin conflictos |
| Fase 1 (`scripts\test.ps1`) | Backend 5/5, frontend 28/28, typecheck y build OK |

Pendiente para fases posteriores: todo lo descrito en [docs/roadmap.md](docs/roadmap.md). El entrenamiento de los modelos corresponde a la Fase 3. Las páginas distintas de Inicio son provisionales.
