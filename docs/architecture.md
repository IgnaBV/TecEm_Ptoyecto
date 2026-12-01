# Arquitectura de RootQuest

## 1. Visión general

RootQuest es una plataforma web educativa para aprender **Sistemas Operativos** (Linux) mediante práctica guiada e inteligencia artificial. El estudiante trabaja en una **terminal Linux virtual** y un **explorador de archivos virtual** —ambos simulados, nunca sobre el sistema operativo real—, completa **misiones**, gana **puntos/XP/niveles/logros**, compite en un **ranking** y consulta un **panel de estadísticas** de los modelos de IA.

La arquitectura es **cliente-servidor**:

- **Cliente**: SPA en React + Vite + TypeScript + Tailwind CSS + React Router + Lucide (Xterm.js y Recharts en fases posteriores).
- **Servidor**: API REST en Python con FastAPI + Uvicorn, SQLAlchemy y Pydantic, sobre **SQLite**.
- **Motores de IA** (fases posteriores): modelos de scikit-learn entrenados localmente y cargados por el backend con joblib.

No se usan microservicios, Docker, Kubernetes ni servicios externos de IA.

## 2. Diagrama

```mermaid
flowchart LR
    subgraph Cliente["Navegador — Frontend (React + Vite, :5173)"]
        UI["Páginas / Componentes"]
        Hooks["Hooks"]
        Services["services/*"]
        ApiClient["apiClient (HTTP centralizado)"]
        UI --> Hooks --> Services --> ApiClient
    end

    subgraph Servidor["Backend monolítico modular (FastAPI + Uvicorn, :8000)"]
        Routers["api/ (routers /api/v1)"]
        BServices["services/ (lógica de negocio)"]
        Schemas["schemas/ (Pydantic)"]
        Models["models/ (SQLAlchemy)"]
        DB["database/ (engine, sesión)"]
        Core["core/ (config, entorno)"]
        Routers --> Schemas
        Routers --> BServices --> Models --> DB
        Core -.-> Routers
        Core -.-> DB
    end

    SQLite[("SQLite<br/>backend/data/rootquest.db")]

    subgraph IA["Motores IA — fase posterior"]
        Edu["Motor educativo<br/>TF-IDF + Logistic Regression"]
        Ada["Motor adaptativo<br/>Gradient Boosting Regressor"]
        Artifacts[("machine_learning/trained_models/*.joblib")]
        Edu --- Artifacts
        Ada --- Artifacts
    end

    ApiClient -- "HTTP/JSON (CORS)" --> Routers
    DB --> SQLite
    BServices -. "carga y predicción (futuro)" .-> IA
```

## 3. Estructura de directorios

La raíz del repositorio actúa como la carpeta `rootquest/` del proyecto.

```text
rootquest/                      (raíz del repositorio)
├── backend/                    API FastAPI (Python)
│   ├── app/
│   │   ├── main.py             Creación de la app, CORS, registro de routers
│   │   ├── api/                Routers HTTP versionados (/api/v1); sin lógica de negocio
│   │   ├── core/               Configuración (variables de entorno vía Pydantic Settings), constantes
│   │   ├── database/           Engine de SQLAlchemy, sesión, Base declarativa, inicialización
│   │   ├── models/             Modelos ORM (tablas SQLite)
│   │   ├── schemas/            Esquemas Pydantic de entrada/salida (contratos de la API)
│   │   └── services/           Lógica de negocio; único lugar que habla con la BD y (futuro) con la IA
│   ├── tests/                  Pruebas con pytest
│   ├── data/                   Base de datos SQLite local (ignorada por Git)
│   ├── requirements*.txt       Dependencias
│   └── .env.example            Plantilla de variables de entorno
├── frontend/                   SPA React + Vite + TypeScript
│   └── src/
│       ├── components/         Componentes de UI reutilizables
│       ├── layouts/            Estructuras de página (barra lateral, cabecera, contenido)
│       ├── pages/              Una página por ruta (Inicio, Laboratorio, Misiones, ...)
│       ├── services/           Cliente HTTP centralizado (apiClient) y servicios por recurso
│       ├── hooks/              Hooks que orquestan estado y llamadas a services
│       ├── types/              Tipos TypeScript compartidos (espejo de los schemas del backend)
│       └── config/             Configuración leída de variables VITE_*, rutas, constantes
├── machine_learning/           Motores de IA (paquete Python; datos y preprocesamiento desde la Fase 2)
│   ├── common/                 Rutas, división train/test por grupos, escritura de reportes
│   ├── educational_model/      Dataset de intents + preprocesamiento NLP/TF-IDF
│   ├── adaptive_model/         Generador sintético + preprocesamiento para Gradient Boosting
│   ├── reports/                Reportes de calidad de los datasets (JSON + Markdown)
│   ├── tests/                  Pruebas pytest del paquete
│   └── trained_models/         Artefactos .joblib (Fase 3, ignorados por Git)
├── scripts/                    Scripts PowerShell: setup, arranque y pruebas
└── docs/                       Documentación (arquitectura, roadmap, contrato)
```

## 4. Flujo de una petición

Ejemplo: la UI muestra el estado del backend consultando `GET /api/v1/health`.

```mermaid
sequenceDiagram
    participant UI as Página/Componente
    participant H as Hook (useHealth)
    participant S as service (healthService)
    participant C as apiClient
    participant R as FastAPI router (api/)
    participant BS as service (backend)
    participant DB as SQLite

    UI->>H: renderiza / solicita datos
    H->>S: getHealth()
    S->>C: get("/health")
    C->>R: HTTP GET {VITE_API_BASE_URL}/health
    R->>BS: obtener estado
    BS->>DB: SELECT 1
    DB-->>BS: ok / error
    BS-->>R: datos
    R-->>C: 200 (ok) o 503 (degraded) + JSON validado por Pydantic
    C-->>S: respuesta tipada o error normalizado
    S-->>H: HealthResponse
    H-->>UI: { data, loading, error }
```

Reglas:

- Los componentes **no** llaman a `fetch` directamente; siempre pasan por un hook/service.
- Los routers **no** acceden a la base de datos directamente; delegan en `services/`.
- Los contratos de datos se definen en `schemas/` (backend) y se reflejan en `types/` (frontend).

## 4b. Pipeline de datos de Machine Learning (Fase 2)

```mermaid
flowchart LR
    subgraph EDU[Motor educativo]
        B1[build_dataset.py] --> R1[(raw/commands.csv)]
        R1 --> P1[preprocessing.py<br/>normalizar · validar · deduplicar]
        P1 --> S1[StratifiedGroupKFold<br/>por group_id, estratificado por intent]
        S1 --> T1[(processed/train.csv<br/>processed/test.csv)]
    end
    subgraph ADA[Motor adaptativo]
        G2[generate_dataset.py<br/>SINTÉTICO, semilla 42] --> R2[(raw/student_performance.csv)]
        R2 --> P2[preprocessing.py<br/>tipos · rangos · ausentes · duplicados]
        P2 --> S2[GroupShuffleSplit<br/>por student_id]
        S2 --> T2[(processed/train.csv<br/>processed/test.csv)]
    end
    P1 --> REP[(reports/*.json, *.md)]
    P2 --> REP
    T1 -. Fase 3 .-> M[trained_models/*.joblib]
    T2 -. Fase 3 .-> M
```

- **Paquete importable:** `machine_learning` es un paquete Python; los scripts se ejecutan como módulos (`python -m machine_learning...`) desde la raíz.
- **Un solo entorno:** se usa el venv del backend (`backend/.venv`), que en la Fase 3 cargará los modelos.
- **Lógica común:** la división por grupos y los reportes viven en `machine_learning/common/`, para no duplicarlos entre motores.
- **Sin fugas:** los splits se hacen por grupos (`group_id` y `student_id`). Las features del motor adaptativo solo usan información anterior a la misión que se predice, y el TF-IDF se ajustará solo con train.
- **Datos sintéticos identificados:** el dataset adaptativo tiene `is_synthetic=True` en todas las filas. El educativo distingue `source = manual` de `source = synthetic_variation`.

## 5. Decisiones técnicas

| Decisión | Justificación |
|---|---|
| **Monolito modular** en el backend | Un solo proceso fácil de ejecutar y depurar en un contexto académico, con separación clara por capas (`api` → `services` → `models`). Permite extraer módulos en el futuro si hiciera falta, sin la complejidad operativa de microservicios. |
| **SQLite** | Cero instalación y cero servidor; un archivo local (`backend/data/rootquest.db`). Suficiente para el volumen previsto. Al usar SQLAlchemy, migrar a PostgreSQL solo requeriría cambiar `DATABASE_URL`. |
| **Monorepo** (la raíz del repo actúa como `rootquest/`) | Frontend, backend, IA, scripts y docs versionados juntos; los cambios que cruzan capas (p. ej. un nuevo endpoint y su consumo) van en un mismo commit. |
| **Cliente HTTP centralizado** (`apiClient`) | Un único punto para URL base, cabeceras, timeouts y normalización de errores; facilita pruebas y cambios futuros (autenticación, reintentos). |
| **Variables de entorno** (`.env` + `.env.example`) | Configuración separada del código. Los `.env` reales están en `.gitignore`; solo se versionan las plantillas `.env.example`. En el frontend solo se exponen variables con prefijo `VITE_`. |
| **API versionada** (`/api/v1`) | Permite evolucionar la API sin romper clientes existentes. |
| **IA local con scikit-learn** | Modelos ligeros, explicables y evaluables (métricas visibles en el panel), sin coste ni dependencia de servicios externos y sin enviar datos de estudiantes a terceros. |
| **Scripts PowerShell 5.1** | El entorno de desarrollo es Windows; los scripts funcionan con la PowerShell incluida en el sistema, sin requerir PowerShell 7. |

## 6. Seguridad

- **Sin credenciales en el código**: toda configuración sensible se lee de variables de entorno; los archivos `.env` no se versionan.
- **Terminal simulada**: la terminal y el sistema de archivos virtuales se implementan como un intérprete y un árbol de archivos en memoria/BD. **Nunca** se ejecutan comandos en el sistema operativo real (sin `subprocess`, `os.system` ni equivalentes con entrada del usuario).
- **Validación de entrada**: todo dato recibido por la API se valida con esquemas Pydantic.
- **CORS restringido**: solo se aceptan los orígenes listados en `CORS_ORIGINS` (por defecto el frontend local).
- **Modelos de IA**: los artefactos `.joblib` se generan localmente; nunca se cargan artefactos de fuentes no confiables (deserializarlos puede ejecutar código).
- **Datos de estudiantes**: no se envían a servicios externos.
