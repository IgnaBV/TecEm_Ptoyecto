# Roadmap de RootQuest

Leyenda: **[ACTUAL]** fase en curso · **[PROPUESTA]** fase posterior propuesta (alcance y orden sujetos a revisión).

---

## Fase 1 — Inicialización del proyecto **[ACTUAL]**

**Objetivos**

- Monorepo con `backend/`, `frontend/`, `machine_learning/`, `scripts/` y `docs/`.
- Backend FastAPI con configuración por variables de entorno, conexión a SQLite y endpoint `GET /api/v1/health`.
- Frontend React + Vite + TypeScript + Tailwind con React Router, layout base y páginas vacías para todas las secciones.
- Cliente HTTP centralizado que consume el health check.
- Scripts de setup, arranque y pruebas; documentación de arquitectura.

**Criterios de aceptación**

- `GET /api/v1/health` responde según `docs/CONTRACT_PHASE1.md` (200 `ok` / 503 `degraded`).
- Swagger disponible en `http://localhost:8000/docs`.
- El frontend navega entre `/`, `/laboratorio`, `/misiones`, `/ranking`, `/progreso`, `/laboratorio-ia` y muestra 404 en rutas desconocidas.
- `.\scripts\test.ps1` termina con código 0 (pytest, typecheck, test y build).
- No hay credenciales en el repositorio.

---

## Fase 2 — Terminal y sistema de archivos virtual **[PROPUESTA]**

**Objetivos**: terminal en el navegador con Xterm.js; intérprete simulado de comandos básicos (`pwd`, `ls`, `cd`, `mkdir`, `touch`, `cat`, `rm`, `echo`, `chmod`...) sobre un sistema de archivos virtual por usuario; explorador de archivos sincronizado con la terminal.

**Criterios de aceptación**: los comandos soportados producen la salida esperada; los cambios se reflejan en el explorador; comandos no soportados devuelven un error claro; ningún comando se ejecuta en el SO real (verificado por pruebas).

## Fase 3 — Misiones **[PROPUESTA]**

**Objetivos**: catálogo de misiones con objetivos verificables sobre el estado del sistema de archivos virtual o los comandos usados; progreso por estudiante.

**Criterios de aceptación**: una misión se marca como completada solo cuando se cumplen sus condiciones; el progreso persiste en SQLite.

## Fase 4 — Tutor IA educativo **[PROPUESTA]**

**Objetivos**: motor educativo (NLP + TF-IDF + Logistic Regression) que interpreta instrucciones en español y recomienda comandos Linux con explicación; dataset propio y script de entrenamiento.

**Criterios de aceptación**: endpoint de recomendación con comando, confianza y alternativas; métricas (accuracy, F1 macro) por encima de un umbral acordado en el conjunto de prueba.

## Fase 5 — Gamificación **[PROPUESTA]**

**Objetivos**: puntos, XP, niveles y logros asociados a misiones y uso de la terminal; página "Mi progreso".

**Criterios de aceptación**: XP y nivel se calculan de forma consistente y persistente; los logros se desbloquean una sola vez y se muestran al estudiante.

## Fase 6 — Motor adaptativo **[PROPUESTA]**

**Objetivos**: Gradient Boosting Regressor que personaliza la recompensa según el desempeño (tiempo, intentos, pistas, nivel).

**Criterios de aceptación**: la recompensa predicha se aplica dentro de límites definidos; métricas MAE/RMSE/R² documentadas; existe recompensa por reglas como respaldo si el modelo no está disponible.

## Fase 7 — Ranking **[PROPUESTA]**

**Objetivos**: clasificación de estudiantes por XP/puntos con filtros (global, periodo).

**Criterios de aceptación**: el orden es correcto y estable ante empates; la página `/ranking` se actualiza con datos reales.

## Fase 8 — Panel de evaluación de modelos (Laboratorio IA) **[PROPUESTA]**

**Objetivos**: página `/laboratorio-ia` con métricas de ambos modelos usando Recharts (matriz de confusión, F1, MAE/RMSE, importancia de variables).

**Criterios de aceptación**: las métricas mostradas coinciden con las generadas en el entrenamiento; el panel funciona aunque algún modelo aún no esté entrenado (estado vacío claro).
