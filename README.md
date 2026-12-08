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
# Modelos de IA (Fase 3; rutas relativas a backend/)
ML_PACKAGE_ROOT=..
ML_MODELS_DIR=../machine_learning/trained_models
ML_REPORTS_DIR=../machine_learning/reports
AI_MODELS_ENABLED=true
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
| Estado de los modelos de IA | http://localhost:8000/api/v1/ai/status |
| Ranking (requiere sesión) | http://localhost:8000/api/v1/ranking |
| Laboratorio IA (frontend) | http://localhost:5173/laboratorio-ia |
| Laboratorio (terminal virtual) | http://localhost:5173/laboratorio |
| Clases y retos de docentes | http://localhost:5173/clases |

Los modelos entrenados no se versionan. En un clon nuevo, entrénalos antes de arrancar el backend (si faltan, los endpoints `/api/v1/ai/*` responden 503 y el resto funciona):

```powershell
.\scripts\train-models.ps1
```

### Docentes y clases

Para crear el primer administrador (después aprueba a los docentes desde **Clases**):

```powershell
.\scripts\set-role.ps1 tu_usuario ADMIN
```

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
├── scripts/            setup.ps1, start-backend.ps1, start-frontend.ps1, start-dev.ps1, test.ps1, train-models.ps1, promote-model.ps1, migrate.ps1, set-role.ps1
└── docs/               Arquitectura, roadmap, contratos, informe SQA y guía visual (docs/design)
```

## Documentación

- [Arquitectura](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Contrato de la Fase 1](docs/CONTRACT_PHASE1.md)
- [Contrato de la Fase 3 (API de IA)](docs/CONTRACT_PHASE3.md)
- [Contrato de la Fase 3.1 (versiones de modelos)](docs/CONTRACT_PHASE3_1.md)
- [Contrato de la Fase 4 (laboratorio)](docs/CONTRACT_PHASE4.md)
- [Contrato de la Fase 5 (tutor contextual)](docs/CONTRACT_PHASE5.md)
- [Contrato de la Fase 5.1 (autenticación y migraciones)](docs/CONTRACT_PHASE5_1.md)
- [Contrato de la Fase 6 (misiones, XP y progreso)](docs/CONTRACT_PHASE6.md)
- [Contrato de la Fase 7 (ranking y bonificación adaptativa)](docs/CONTRACT_PHASE7.md)
- [Contrato de la Fase 8 (dashboard y Laboratorio IA)](docs/CONTRACT_PHASE8.md)
- [Contrato de las Fases 8.1 a 8.3 (docentes, clases y retos)](docs/CONTRACT_PHASE8_X.md)
- [Informe SQA (Fases 1 a 10)](docs/informe-sqa.md)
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

usuario123456
admin123