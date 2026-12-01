# Roadmap de RootQuest

Leyenda:
- **[COMPLETADA]**: fase terminada y verificada.
- **[ACTUAL]**: fase en curso.
- **[PROPUESTA]**: fase posterior propuesta. El alcance y el orden pueden cambiar; los define el responsable del proyecto en cada fase.

---

## Fase 1: Inicialización del proyecto **[COMPLETADA]**

**Objetivos**
- Monorepo con `backend/`, `frontend/`, `machine_learning/`, `scripts/` y `docs/`.
- Backend FastAPI configurado por variables de entorno, con conexión a SQLite y el endpoint `GET /api/v1/health`.
- Frontend React + Vite + TypeScript + Tailwind con React Router, layout base, páginas provisionales e identidad visual (ver [design/visual-guide.md](design/visual-guide.md)).
- Cliente HTTP centralizado que consume el health check.
- Scripts de instalación, arranque y pruebas, y documentación de la arquitectura.

**Criterios de aceptación (cumplidos)**
- `GET /api/v1/health` responde según `docs/CONTRACT_PHASE1.md`: 200 `ok` o 503 `degraded`.
- Swagger está disponible y la navegación funciona en las 6 secciones y en el 404.
- `.\scripts\test.ps1` termina con código 0.
- No hay credenciales en el repositorio.

---

## Fase 2: Datasets y preprocesamiento **[ACTUAL]**

**Objetivos**
- Dependencias de ML registradas: scikit-learn, pandas, numpy y joblib.
- Dataset del motor educativo: instrucciones en español etiquetadas en 10 intents de comandos Linux, con `group_id` para evitar fugas entre frases similares.
- Pipeline de preprocesamiento NLP: normalización, validación, deduplicación, vectorizadores TF-IDF candidatos (sin ajustar) y división 80/20 estratificada por grupos.
- Generador reproducible de datos **sintéticos** de rendimiento para el motor adaptativo, con objetivo `next_mission_attempts`.
- Preprocesamiento del motor adaptativo: validación de tipos, rangos y ausentes, selección de features sin fuga y división 80/20 por estudiante.
- Reportes de calidad en JSON y Markdown en `machine_learning/reports/`.

**Criterios de aceptación**
- Datasets y splits regenerables con un comando y de forma determinista.
- 0 grupos (`group_id` / `student_id`) compartidos entre train y test.
- Tests de `machine_learning/tests/` en verde, sin regresiones en la Fase 1.
- No se entrena ningún modelo.

---

## Fase 3: Entrenamiento y evaluación de modelos **[PROPUESTA]**

**Objetivos**
- **Motor educativo:** ajustar TF-IDF solo con train y entrenar Logistic Regression, comparando las configuraciones candidatas con validación cruzada por grupos.
- **Motor adaptativo:** entrenar Gradient Boosting Regressor.
- Serializar los modelos en `trained_models/` con joblib.

**Criterios de aceptación**
- **Motor educativo:** reporta accuracy y F1 macro, más una matriz de confusión.
- **Motor adaptativo:** reporta MAE, RMSE y R², comparados con un baseline simple.
- **Ambos:** las métricas se calculan sobre test, que no se usa para elegir hiperparámetros.

## Fase 4: Terminal y sistema de archivos virtual **[PROPUESTA]**

**Objetivos**: terminal en el navegador con Xterm.js e intérprete simulado de comandos básicos sobre un sistema de archivos virtual, con un explorador sincronizado.

**Criterios de aceptación**: ningún comando se ejecuta en el SO real (verificado por pruebas) y los comandos no soportados devuelven un error claro.

## Fase 5: Tutor IA y misiones **[PROPUESTA]**

**Objetivos**: un endpoint de recomendación de comandos con el motor educativo y un catálogo de misiones con condiciones verificables sobre el sistema de archivos virtual.

## Fase 6: Gamificación, recompensas adaptativas y ranking **[PROPUESTA]**

**Objetivos**:
- Puntos, XP, niveles y logros.
- Un servicio de recompensas del backend que use la predicción de dificultad del motor adaptativo. La política de recompensas es independiente del modelo y tiene un respaldo por reglas.
- Ranking entre estudiantes.

## Fase 7: Laboratorio IA **[PROPUESTA]**

**Objetivos**: la página `/laboratorio-ia` muestra, con Recharts, los reportes de datasets (`machine_learning/reports/`) y las métricas reales de entrenamiento.
