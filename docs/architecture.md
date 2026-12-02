# Arquitectura de RootQuest

## 1. Visión general

RootQuest es una plataforma web educativa para aprender **Sistemas Operativos** (Linux) mediante práctica guiada e inteligencia artificial. El estudiante trabaja en una **terminal Linux virtual** y un **explorador de archivos virtual** —ambos simulados, nunca sobre el sistema operativo real—, completa **misiones**, gana **puntos/XP/niveles/logros**, compite en un **ranking** y consulta un **panel de estadísticas** de los modelos de IA.

La arquitectura es **cliente-servidor**:

- **Cliente**: SPA en React + Vite + TypeScript + Tailwind CSS + React Router + Lucide (Xterm.js y Recharts en fases posteriores).
- **Servidor**: API REST en Python con FastAPI + Uvicorn, SQLAlchemy y Pydantic, sobre **SQLite**.
- **Motores de IA** (desde la Fase 3): modelos de scikit-learn entrenados localmente y cargados por el backend con joblib al arrancar.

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

    subgraph IA["Motores IA (Fase 3)"]
        Edu["Motor educativo<br/>TF-IDF + Logistic Regression"]
        Ada["Motor adaptativo<br/>Gradient Boosting Regressor"]
        Artifacts[("machine_learning/trained_models/*.joblib")]
        Edu --- Artifacts
        Ada --- Artifacts
    end

    ApiClient -- "HTTP/JSON (CORS)" --> Routers
    DB --> SQLite
    BServices -- "services/ai: carga al iniciar y predicción" --> IA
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
│   │   └── services/           Lógica de negocio; único lugar que habla con la BD y con la IA (services/ai)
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
    T1 --> M[trained_models/*.joblib]
    T2 --> M
```

- **Paquete importable:** `machine_learning` es un paquete Python; los scripts se ejecutan como módulos (`python -m machine_learning...`) desde la raíz.
- **Un solo entorno:** se usa el venv del backend (`backend/.venv`), que también carga los modelos.
- **Lógica común:** la división por grupos y los reportes viven en `machine_learning/common/`, para no duplicarlos entre motores.
- **Sin fugas:** los splits se hacen por grupos (`group_id` y `student_id`). Las features del motor adaptativo solo usan información anterior a la misión que se predice, y el TF-IDF se ajustará solo con train.
- **Datos sintéticos identificados:** el dataset adaptativo tiene `is_synthetic=True` en todas las filas. El educativo distingue `source = manual` de `source = synthetic_variation`.

## 4c. Entrenamiento e integración de los modelos (Fase 3)

```mermaid
flowchart LR
    T[(processed/train.csv)] --> TR[train.py<br/>CV por grupos · baselines Dummy]
    TR --> A[(trained_models/*.joblib<br/>+ *_metadata.json con SHA-256)]
    TR --> RP[(reports/*_training_report.json/md)]
    TE[(processed/test.csv)] --> EV[evaluate.py] --> RP
    A --> REG[backend services/ai/registry.py<br/>load_artifact al iniciar]
    REG --> INF[inference_service.py]
    INF --> API["/api/v1/ai/*"]
    RP --> MET[metrics_service.py] --> API
```

- **Entrenamiento:** `scripts/train-models.ps1` ejecuta `train` y `evaluate` de cada motor como módulos desde la raíz. Test solo se usa en `evaluate.py`; hiperparámetros y umbrales de abstención se eligen con CV sobre train (y un conjunto OOD de calibración aparte).
- **Carga:** el `lifespan` de FastAPI carga ambos artefactos una vez. `load_artifact` comprueba primero el SHA-256 registrado en los metadatos; si algo falla, el motor queda como no disponible y sus endpoints responden 503 con un código corto (sin rutas internas), sin afectar a `/health`.
- **`sys.path`:** los pickles de joblib referencian clases de `machine_learning.*`. `services/ai/ml_path.py` añade `ML_PACKAGE_ROOT` (la raíz del repo) a `sys.path` antes de cargar.
- **Configuración:** `ML_PACKAGE_ROOT`, `ML_MODELS_DIR`, `ML_REPORTS_DIR` y `AI_MODELS_ENABLED` en `backend/.env`.
- **Endpoints:** `GET /ai/status`, `POST /ai/educational/predict`, `POST /ai/adaptive/predict`, `GET /ai/metrics`. Las entradas se validan con Pydantic estricto (`extra="forbid"`, sin NaN/Infinity → 422). El contrato completo está en [CONTRACT_PHASE3.md](CONTRACT_PHASE3.md).
- **Versionado (Fase 3.1):** cada entrenamiento escribe en `trained_models/versions/<motor>/<X.Y.Z>/` y `reports/versions/<motor>/<X.Y.Z>/`. El activo (raíz de `trained_models/` y `reports/`) solo cambia con `machine_learning.manage_models promote` (`scripts/promote-model.ps1`), que verifica el SHA-256. El backend no cambia: carga siempre los nombres fijos de la raíz. Ver [CONTRACT_PHASE3_1.md](CONTRACT_PHASE3_1.md).
- **Evaluación independiente:** `educational_model/data/evaluation/` está congelada por hash (`MANIFEST.json`) y ningún paso de entrenamiento o calibración la lee (lo verifican tests).
- **Separación de responsabilidades:** el motor adaptativo solo predice dificultad (intentos); la política de recompensas será un servicio aparte en fases posteriores.

## 4d. Laboratorio (Fase 4)

Terminal Linux **simulada**: el backend es dueño del estado (sistema de archivos virtual, directorio actual e historial) y el frontend solo muestra lo que recibe. Contrato completo: [CONTRACT_PHASE4.md](CONTRACT_PHASE4.md).

```mermaid
flowchart LR
    API["/api/v1/lab/*<br/>endpoints/lab.py (sin lógica)"] --> F[facade.py]
    F --> SS[session_service.py<br/>token · TTL · capacidad · reset]
    F --> EN[engine.py<br/>candado por sesión · 1 transacción]
    EN --> P[parser.py<br/>shlex · validación]
    EN --> REG[commands/<br/>registro de 11 comandos]
    REG --> VFS[vfs.py<br/>árbol en SQLite]
    EN --> HS[history_service.py]
    VFS --> DB[(lab_nodes)]
    HS --> DB2[(lab_command_executions)]
    SS --> DB3[(lab_sessions)]
```

- **Capas (`app/services/lab/`):**
  - `parser.py`: recorta (espacios y tabuladores), aplica la longitud máxima, rechaza caracteres de control y construcciones de shell fuera de comillas (`|`, `>`, `;`, `&&`, `$(…)`, `` ` ``, `$VAR`, comodines…) con un mensaje educativo y tokeniza con `shlex` (`posix`, `punctuation_chars`, `whitespace_split`; `#` es un carácter normal). Detecta comando desconocido (127) y opciones no soportadas (`-x`; `--` termina las opciones).
  - `commands/`: un módulo por comando (`mkdir`, `touch`, `ls`, `cd`, `pwd`, `rm`, `cp`, `mv`, `cat`, `clear`, `help`) y un registro explícito `COMMAND_REGISTRY` con metadatos de ayuda (`summary`, `usage`, `examples`, `notes`, `related_intent`). Los intents se copian como constantes (`commands/intents.py`): el laboratorio no importa `machine_learning`.
  - `vfs.py`: carga los nodos de la sesión en un índice en memoria `padre → {nombre: nodo}` y aplica cada cambio a la vez al ORM y al índice. Resuelve rutas absolutas y relativas con `.`, `..`, `~` y `~/…` (`..` en `/` se queda en `/`), valida nombres, impide duplicados y ciclos (mover un directorio dentro de sí mismo) y aplica los límites.
  - `engine.py`: analiza → despacha → resultado estructurado (`ExecutionOutcome`), mide la duración con `time.perf_counter` y guarda la ejecución.
  - `session_service.py` (creación con token, verificación, estado, árbol, reset, purga por TTL, capacidad) e `history_service.py` (registro, paginación, recorte).
- **Modelo de datos:** `lab_sessions` (token como SHA-256, `cwd_node_id` guarda el **id** del directorio actual, así que la ruta se recalcula si se mueve un ancestro), `lab_nodes` (`UNIQUE(session_id, parent_id, name)`, nombres sensibles a mayúsculas) y `lab_command_executions`. Las crea `init_db()` (`create_all`). Para que funcionen los `ON DELETE CASCADE`, `database/session.py` ejecuta `PRAGMA foreign_keys=ON` en cada conexión SQLite nueva (listener `connect`); el ciclo `lab_sessions ↔ lab_nodes` se declara con `use_alter`.
- **Sesiones anónimas:** `POST /lab/sessions` devuelve `session_id` y un `token` (`secrets.token_urlsafe(32)`) una sola vez. Las demás rutas exigen `X-Lab-Token`; se compara `sha256(token)` con `hmac.compare_digest` (401 sin cabecera, 403 token incorrecto, 404 sesión inexistente o caducada). Todas las consultas filtran por `session_id`. Al crear una sesión se purgan las caducadas (`LAB_SESSION_TTL_DAYS`); si se supera `LAB_MAX_SESSIONS`, 503 `lab_capacity_reached`.
- **Atomicidad y concurrencia:** cada ejecución (cambios del VFS + registro en el historial + cwd y actividad de la sesión) es una única transacción con rollback ante cualquier excepción. Las ejecuciones y el reset de una misma sesión se serializan con un candado por sesión en el proceso (`threading.Lock` en un `WeakValueDictionary`).
- **Seguridad:** `app/services/lab` y `endpoints/lab.py` no importan `subprocess`, `os`, `pty`, `shutil`, `pathlib`, `io`… ni llaman a `eval`, `exec`, `system` u `open`; `tests/test_lab_security.py` lo verifica con `ast`, y comprueba que rutas como `../../../../etc/passwd`, `/etc/passwd` o `C:\Windows` solo se resuelven dentro del VFS y que ningún comando crea archivos en disco. Las entradas son Pydantic estrictos con `extra="forbid"`; el token nunca se guarda en claro ni se devuelve después de crear la sesión.
- **Límites** (`LAB_*` en `core/config.py` y `.env.example`): longitud de orden (500) y de ruta (1024), argumentos (32), tamaño de archivo (64 KiB), nodos por sesión (500, sin contar `/`), profundidad (16), historial (1000; se borran los más antiguos), sesiones (1000) y TTL (30 días).
- **Limitaciones de la simulación:** no hay procesos, usuarios, permisos, enlaces, variables, tuberías, redirecciones ni comodines; solo los 11 comandos y sin opciones (`-l`, `-r`, `-p`…). No hay comando para escribir contenido en archivos (`touch` crea archivos vacíos). `rm` no borra directorios. El candado es por proceso: con varios procesos del servidor habría que llevarlo a la base de datos.
- **Preparación para el tutor y las misiones:** cada ejecución queda guardada de forma estructurada (`command`, `args`, `status`, `exit_code`, `cwd_before`/`cwd_after`, `filesystem_changed`, `duration_ms`) y `GET /lab/commands` expone el `related_intent` de cada comando. Así un tutor puede comparar la intención predicha con lo que el estudiante ejecutó, y una misión puede validarse **por estado** consultando el VFS (`VirtualFileSystem.load(...).lookup("/home/estudiante/proyectos/notas.txt", root)`) en lugar de analizar texto.

## 4e. Tutor contextual (Fase 5)

El tutor está integrado en el laboratorio y **solo lee**: nunca ejecuta comandos reales ni simulados, no hace `commit`, no toma el candado de sesión y no modifica el VFS, el historial ni el directorio actual. Contrato completo: [CONTRACT_PHASE5.md](CONTRACT_PHASE5.md).

```mermaid
flowchart LR
    API["/api/v1/lab/sessions/{id}/tutor/*<br/>endpoints/tutor.py (sin lógica)"] --> AUTH[get_authorized_lab_session<br/>X-Lab-Token · reutilizado]
    API --> RL[rate_limit.py<br/>20/min por sesión]
    API --> S[service.py · TutorService]
    S --> I[interpretation.py]
    I --> INF[ai/inference_service<br/>EducationalPredictor 2.0.0]
    S --> P[parameters.py<br/>regex sobre el texto original]
    S --> V[validation.py<br/>parser + VFS.lookup]
    S --> C[context.py<br/>solo lectura y acotado]
    S --> D[diagnostics.py<br/>registros reales del historial]
    S --> R[responses.py<br/>CATALOG + COMMAND_REGISTRY]
    C --> VFS[(lab_nodes)]
    C --> H[(lab_command_executions)]
```

Los módulos están en `app/services/tutor/`:

- `interpretation.py` envuelve `predict_educational` (no duplica la inferencia) y descarta las probabilidades. Antes de llamar al modelo detecta comandos y opciones que el simulador no tiene (`rm -r`, `grep`, `chmod`…). Después aplica la regla de coherencia: si el texto tiene un verbo destructivo o de movimiento y el modelo propone otra intención, el tutor pide aclaración.
- `parameters.py` extrae parámetros de forma conservadora del texto original, respetando mayúsculas y extensiones. Usa comillas, marcadores (`llamada`, `con el nombre`…), tokens con extensión, rutas y patrones de origen y destino (`X como Y`, `X a Y`). Nunca inventa nombres.
- `validation.py` comprueba cada comando recomendado y cada ejemplo:
  - debe pasar `parse_command` y `validate_name`;
  - debe ser coherente con el VFS: que el nombre a crear no exista, que el origen exista y sea del tipo correcto, y que el destino no sobrescriba un archivo;
  - si no hay coincidencia exacta, propone coincidencias aproximadas con `difflib`. Nunca elige una sola automáticamente.
- `context.py` reúne el contexto de la sesión autorizada: directorio actual, hasta 50 entradas del directorio, las últimas 5 ejecuciones y los comandos soportados.
- `diagnostics.py` clasifica una ejecución registrada según su `status`, el `stderr` real y lo que devuelve `parse_command`, que es puro. Los casos son:
  - directorio o archivo inexistente;
  - falta un operando o sobran argumentos;
  - el nombre ya existe;
  - se esperaba un archivo y es un directorio, o al revés;
  - ruta protegida;
  - comando desconocido;
  - opción no soportada;
  - comillas sin cerrar;
  - construcción de shell no soportada.
- `responses.py` construye el `TutorResponse`. La explicación sale de `CATALOG`; la sintaxis y los ejemplos salen de `COMMAND_REGISTRY`, que describe lo que el simulador admite de verdad. Las opciones del catálogo que el laboratorio no tiene se señalan en una nota.
- `service.py` orquesta los tres modos: consulta (`message`), ayuda rápida (`topic`, sin modelo) y explicación de error. Incluye `TutorPolicy` con valores fijos, preparada para las misiones de la Fase 6.

Si el modelo no está disponible, `message` responde `model_unavailable` y siguen funcionando el diagnóstico de errores, la ayuda rápida y todo el laboratorio.

En el frontend:
- `features/tutor/`: `TutorPanel`, `TutorMessageView`, `CommandBlock`, `TutorSheet` (móvil y pantallas de menos de 1280 px), `ReplaceLineDialog` y `tutorText`, que muestra texto plano y pasa las comillas invertidas a `<code>`.
- `hooks/useTutor.ts` guarda la conversación en memoria, separada por sesión, y la borra al reiniciar.
- `services/tutorService.ts` habla con la API del tutor.
- La inserción usa `LabTerminalController.insertLine`, que sanea con `LineEditor.replace`, nunca envía y pide confirmación si ya hay una línea escrita.
- El clic derecho en la terminal pega donde está el cursor, también saneado y sin ejecutar.

## 4f. Autenticación, estudiantes y migraciones (Fase 5.1)

Contrato completo: [CONTRACT_PHASE5_1.md](CONTRACT_PHASE5_1.md).

```mermaid
flowchart LR
    FE["Frontend<br/>AuthProvider · csrfStore (memoria)"] -- "cookie rq_session (HttpOnly)<br/>+ X-CSRF-Token" --> API["/auth · /users/me · /lab/me · claim"]
    FE -- "X-Lab-Token (invitado)" --> LAB["/lab/sessions/{id}/* y /tutor/*"]
    API --> SVC[services/auth<br/>Argon2id · sesiones · límites]
    LAB --> DEP[get_authorized_lab_session<br/>personal: cookie del dueño · anónimo: token]
    SVC --> U[(users)]
    SVC --> S[(auth_sessions)]
    DEP --> L[(lab_sessions<br/>user_id · claimed_at · archived_at)]
```

### Esquema y migraciones

- Alembic se encuentra en `backend/alembic/`. Hay dos revisiones:
  - `0001_baseline` reproduce exactamente el esquema de la Fase 4.
  - `0002_users_auth` crea `users` y `auth_sessions`, y añade a `lab_sessions` una FK `user_id` con `ON DELETE SET NULL`, las columnas `claimed_at` y `archived_at`, y el índice único parcial "un laboratorio activo por estudiante".
- Al arrancar, `init_db()` llama a `ensure_schema()`, que distingue cuatro casos:
  - base vacía → `upgrade head`;
  - base versionada → copia de seguridad y `upgrade`;
  - base heredada → `verify_baseline`, copia, `stamp 0001` y `upgrade`;
  - cualquier otro caso → error, sin tocar nada.
- Las copias se guardan en `backend/data/backups/` con la API de copia de `sqlite3`.
- Durante la migración se desactiva `PRAGMA foreign_keys`. Si no, la reconstrucción por lotes de `lab_sessions` dispararía el `ON DELETE CASCADE` y borraría nodos e historial.
- CLI: `python -m app.database.migrate status|verify|backup|upgrade`, o `scripts/migrate.ps1`.

### Autenticación (`app/services/auth/`, `app/api/deps_auth.py`)

- **Contraseñas:** Argon2id con `argon2-cffi` y sus parámetros por defecto, de 12 a 128 caracteres. Admiten frases. En el login se compara contra un hash ficticio cuando el usuario no existe, para no delatar qué emails están registrados.
- **Sesiones de servidor:**
  - token `secrets.token_urlsafe(32)`, del que solo se guarda el SHA-256;
  - caducan a los 7 días, se pueden revocar y como máximo hay 10 por usuario;
  - persisten tras reiniciar el backend porque viven en `auth_sessions`.
- **Cookie:** `rq_session` con `HttpOnly`, `SameSite=Lax`, `Path=/api` y `Secure` en producción.
- **CSRF:**
  - Token sincronizado por sesión: se devuelve en `register`, `login` y `/auth/me`, el frontend lo guarda solo en memoria y lo envía en `X-CSRF-Token`.
  - Además se valida `Origin` contra la lista de orígenes permitidos.
  - Login y registro se protegen con `Origin`, JSON obligatorio y `SameSite`.
- **CORS:** orígenes explícitos (se rechaza `*`), con credenciales y solo los métodos y cabeceras que se usan.
- **Límites:** 5 logins por minuto por IP y por email, y 10 registros por hora por IP, en memoria del proceso.
- **Registro:** el público siempre crea `STUDENT`. Los esquemas usan `extra="forbid"`, así que enviar `role` o `status` da 422.
- **Errores 422:** las respuestas de validación ocultan los campos `password`, `token` y `csrf`.

### Laboratorio personal

- **Autorización** (`get_authorized_lab_session`):
  - **Laboratorio personal:** exige la cookie de su dueño. Sin cookie → 401; otro usuario o laboratorio archivado → 404. `X-Lab-Token` se ignora. Las operaciones que cambian estado exigen además CSRF.
  - **Laboratorio anónimo:** se mantiene igual que en la Fase 4.
  - El tutor reutiliza esta misma dependencia, así que hereda la protección.
- **Vinculación** (`personal_service.claim_session`), en una sola transacción:
  - verifica la cookie, el CSRF y el `X-Lab-Token`;
  - si el usuario ya tiene un laboratorio activo, responde 409; con `replace_active=true` archiva el anterior en lugar de borrarlo;
  - asigna `user_id` y rota `token_hash`, de modo que el token anónimo anterior deja de valer.
- **Caducidad y capacidad:** el TTL, la purga y `LAB_MAX_SESSIONS` solo afectan a los laboratorios anónimos.

### Frontend

- **Estado de autenticación:**
  - `AuthProvider` consulta `GET /auth/me` al arrancar. Estados: `loading`, `authenticated`, `guest` y `error`, más el aviso de sesión caducada.
  - `apiClient` envía `credentials: 'include'` y `X-CSRF-Token`.
- **Rutas:**
  - `RequireAuth` protege `/perfil`, `/progreso` y `/ranking`.
  - `next` solo acepta rutas internas.
- **Pantallas:**
  - `/acceso`, `/registro` (con `AuthLayout`) y `/perfil`.
  - `AccountMenu` en la barra superior.
  - En el laboratorio, `LabAccountNotice` muestra el aviso de vinculación y el diálogo de conflicto, y `LabInfoPanel` indica "Laboratorio personal" o "Invitado".
- **Almacenamiento:** `localStorage` solo guarda el token del laboratorio de invitado. La autenticación nunca se guarda en el navegador fuera de la cookie HttpOnly.

### Preparado para la Fase 6

Las misiones, intentos, ayudas, XP, niveles y logros se colgaron de `users.id` en la Fase 6 (§4g). El ranking queda para la Fase 7.

## 4g. Misiones, experiencia y progreso (Fase 6)

Contrato completo: [CONTRACT_PHASE6.md](CONTRACT_PHASE6.md).

```mermaid
flowchart LR
    FE["Frontend<br/>MisionesPage · MisionActivaPage · ProgresoPage"] -- "cookie + X-CSRF-Token" --> API["/missions · /progress<br/>endpoints (sin lógica)"]
    FE -- "LabWorkspace (terminal · explorador · tutor)" --> LAB["/lab/sessions/{env}/* y /tutor/*"]
    API --> LC[missions/lifecycle.py<br/>start · execute · validate · hint · restart · abandon]
    LC --> ENV[missions/environment.py<br/>entorno kind='mission']
    LC --> EV[missions/evaluator.py<br/>solo lectura]
    LC --> RW[progress/rewards.py<br/>libro de XP]
    LC --> AC[progress/achievements.py]
    LC --> HE[progress/help_events.py]
    ENV --> ENG[lab/engine.py<br/>VFS · historial · candado]
    EV --> COND[missions/conditions.py<br/>match cerrado]
    API --> PERF[progress/performance.py<br/>adaptive_features.py]
    CAT[(missions/catalog.py<br/>código)] -. "sync_catalog" .-> M[(missions · achievements)]
```

### Tipos de entorno

- `lab_sessions.kind` (`String(16)`, `CHECK IN ('lab','mission')`, por defecto `'lab'`) distingue el laboratorio libre del entorno de un intento. Las filas existentes quedan como `lab`.
- `kind='mission'` siempre tiene `user_id`. Se accede con la cookie del dueño, nunca con `X-Lab-Token`, y no se purga por TTL: se archiva al terminar el intento.
- El índice parcial `uq_lab_sessions_active_user` cubre solo `kind = 'lab'`, así que un estudiante tiene un laboratorio personal activo y los entornos de misión no cuentan.
- Las rutas del laboratorio libre rechazan los entornos de misión: `claim` devuelve 404 y `execute`/`reset` devuelven 409 `mission_environment`. Las lecturas (estado, sistema de archivos e historial) siguen permitidas al dueño, y `LabWorkspace` las reutiliza.

### Catálogo y sincronización

- El catálogo es código: `services/missions/catalog.py` (`MissionSpec`, 12 misiones en 3 capítulos) y `services/progress/achievements_catalog.py`. Define objetivos, condiciones, pistas y estado inicial.
- Las tablas `missions` y `achievements` son una proyección para integridad referencial y consultas. `sync_catalog` (`services/missions/sync.py`) hace upsert por `id`, es idempotente y nunca borra; un elemento retirado queda con `available = false`.
- `init_db()` lo ejecuta después de `ensure_schema`; los tests lo ejecutan desde `conftest`.

### Evaluador declarativo

- Una condición es un dataclass inmutable con un `kind` cerrado (`path_exists`, `path_absent`, `file_content_equals`, `cwd_is`, `command_succeeded`, `visited`). `conditions.evaluate` la resuelve con un `match`.
- No hay `eval`, `exec` ni código del catálogo. Las condiciones leen el estado del VFS (`path_*`, `file_content_equals`, `cwd_is`) o el historial del entorno desde el último reinicio (`command_succeeded`, `visited`).
- Un objetivo combina sus condiciones con AND. La misión se completa cuando todos sus objetivos se cumplen en la misma evaluación.
- El evaluador nunca escribe, ni hace `commit`. Reutiliza `VirtualFileSystem`, el parser y `engine.execute`; no hay un segundo simulador.

### Ciclo de vida y concurrencia

- Estados de una misión para el estudiante (calculados, no guardados): `completed`, `in_progress`, `available` o `locked`. Un intento pasa de `active` a `completed`, `abandoned` o `expired`, y esos estados son terminales.
- **Un intento activo por estudiante:** índice parcial `uq_mission_attempts_active_user` (`UNIQUE(user_id) WHERE status = 'active'`). Si `start` pierde una carrera, se hace rollback y se devuelve el intento activo existente.
- **Contadores atómicos:** `execute` y `validate` usan `UPDATE ... SET contador = contador + 1` y comprueban `rowcount`.
- **Finalización única:** `validate` hace `UPDATE ... SET status='completed' WHERE id=? AND status='active'` dentro de la misma transacción que la recompensa, los logros y el archivado del entorno. Si `rowcount == 0`, otra petición ganó y se devuelve el resumen existente.
- **Savepoints:** la recompensa (`grant_mission_completion`) y cada logro se insertan con `begin_nested()`. Un `IntegrityError` se trata como «ya existe» sin abortar la transacción principal.
- **Unicidad de `operation_key`:** `xp_transactions.operation_key` (`mission_completion:{user_id}:{mission_id}`) es `UNIQUE`. La recompensa base se entrega una sola vez por estudiante y misión, aunque haya reintentos o peticiones simultáneas.
- Las pistas se revelan en orden y `UNIQUE(attempt_id, hint_level)` evita registrar dos veces el mismo nivel. `restart` reconstruye el entorno y conserva los contadores del intento.
- `start` aplica un límite por usuario (`MISSION_START_RATE_LIMIT_PER_HOUR`, 30); es en memoria del proceso, como el del tutor. Los intentos sin actividad más de `MISSION_ATTEMPT_TTL_HOURS` (72) pasan a `expired` al consultarlos.

### Recompensas, niveles y logros

- `RewardResult.xp_awarded` sale solo de `missions.xp_reward`; el cliente no influye. `bonus_xp` queda reservado para la Fase 7 y vale siempre 0.
- El XP total es `SUM(xp_transactions.amount)`. El nivel se calcula en `levels.level_for` a partir de la tabla fija de 6 niveles; no se guardan ni el total ni el nivel.
- Los logros no dan XP. Se evalúan en la misma transacción que la finalización, y `user_achievements` tiene `UNIQUE(user_id, achievement_id)`. Una repetición (`is_replay`) no da XP, pero sí puede dar logros.

### Rendimiento y características adaptativas

- `services/progress/performance.py` calcula por intento el tiempo de permanencia (`elapsed_seconds`), los contadores de comandos, `help_requests` y `hints_used`. Las tasas valen `None` si el denominador es 0; nunca se inventa un 0.
- `services/progress/help_events.py` registra en `mission_help_events` las pistas (`hint`) y las peticiones del tutor (`tutor_*`) de los entornos de misión. Las sugerencias del tutor no se registran.
- `adaptive_features.compute_features` calcula las características del modelo 2.0.0 usando solo intentos con `ended_at` anterior a la misión que se predice. **No llama a `AdaptivePredictor`.** Cada característica se marca como `compatible`, `approximation` (`accuracy`: tasa de éxito de comandos, no ejercicios; `average_time_seconds`: tiempo de permanencia) o `scale_mismatch` (`progress_rate`: se divide entre 12 misiones reales, no entre 40 del temario sintético, y no se reescala).
- Con 0 misiones completadas, `ready=false` y `reason='insufficient_history'`, y las características dependientes valen `None`.
- Al iniciar un intento se guarda `features_snapshot` para construir filas de entrenamiento sin fuga en la Fase 7.

### Tutor en modo misión

- `services/tutor/service.py` define `FREE_POLICY` y `MISSION_POLICY` (`reveal_full_command=False`, `insertable_commands=False`). `endpoints/tutor.py` elige la política por `lab_session.kind`; ningún campo de la petición la cambia.
- En modo misión, toda respuesta sale con `command=None` y `example=None`, con la nota de que el tutor orienta pero no escribe la orden completa. El frontend no muestra el botón de insertar cuando no hay `command`.

### Endpoints y frontend

- `/api/v1/missions`: catálogo, `active`, detalle, `start`, `execute`, `validate`, `hint`, `restart` y `abandon` (ver §10.1 del contrato). Las rutas fijas `/active` y `/attempts/...` se declaran antes de `/{mission_id}`.
- `/api/v1/progress`: solo GET, todo autenticado (`me`, `history`, `achievements`, `xp` y `performance`). No expone `operation_key`.
- El frontend tiene tres pantallas: `MisionesPage` (catálogo por capítulos y estados), `MisionActivaPage` (misión en curso) y `ProgresoPage`.
- `features/lab/LabWorkspace` (terminal, explorador y tutor) lo usan tanto el laboratorio como `MisionActivaPage`. Solo cambian el origen de los datos y los controles: en misión, la terminal ejecuta por `/missions/attempts/{id}/execute` y el resumen aparece solo cuando el backend responde `completed=true`.

Módulos nuevos:
- `backend/app/services/missions/`: `catalog`, `conditions`, `evaluator`, `environment`, `lifecycle`, `paths`, `presenter`, `rate_limit` y `sync`.
- `backend/app/services/progress/`: `achievements`, `achievements_catalog`, `adaptive_features`, `help_events`, `levels`, `performance`, `rewards` y `views`.
- Tablas nuevas (migración `0003_missions`): `missions`, `mission_attempts`, `mission_help_events`, `xp_transactions`, `achievements` y `user_achievements`; y la columna `lab_sessions.kind`.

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
- **Modelos de IA**: los artefactos `.joblib` se generan localmente; nunca se cargan artefactos de fuentes no confiables (deserializarlos puede ejecutar código). El backend solo carga desde `ML_MODELS_DIR` y verifica el SHA-256 registrado en los metadatos antes de deserializar.
- **Datos de estudiantes**: no se envían a servicios externos.
