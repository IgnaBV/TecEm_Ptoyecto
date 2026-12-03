# Roadmap de RootQuest

## Resumen del proyecto

### Qué es RootQuest

RootQuest es una plataforma educativa gamificada para aprender Sistemas Operativos, centrada en los comandos de Linux. El estudiante practica en una terminal virtual, resuelve misiones prácticas y recibe ayuda de inteligencia artificial.

El proyecto incorpora dos modelos de IA:

| Modelo | Técnica | Para qué sirve |
|---|---|---|
| Motor educativo | NLP con TF-IDF y Logistic Regression | Interpreta instrucciones en lenguaje natural y da asistencia educativa mediante un tutor inteligente. |
| Motor adaptativo | Gradient Boosting Regressor | Predice las dificultades de aprendizaje del estudiante para personalizar las recompensas y equilibrar la competencia, incentivando a quienes están en posiciones inferiores del ranking. Integrado en las recompensas desde la Fase 7. |

### Fases completadas

| Fase | Contenido |
|---|---|
| 1. Arquitectura | Configuración del proyecto: frontend, backend y base de datos. |
| 2. Datasets | Generación, limpieza y preprocesamiento de los datos de ambos modelos. |
| 3. Machine Learning | Entrenamiento, evaluación e integración de los modelos. |
| 3.1. Optimización | Ampliación de los datasets y mejora del rendimiento de los modelos. |
| 4. Laboratorio virtual | Terminal Linux simulada, sistema de archivos, explorador e historial de comandos. |
| 5. Tutor inteligente | Integración del modelo NLP con el laboratorio para interpretar instrucciones, explicar comandos y diagnosticar errores. |
| 5.1. Autenticación | Registro, inicio de sesión, perfiles, laboratorios personales, seguridad y migraciones. |
| 6. Gamificación | Misiones, experiencia, niveles, logros, validación automática y seguimiento del rendimiento. |
| 7. Ranking adaptativo | Ranking competitivo y bonificaciones de XP calculadas con Gradient Boosting. |
| 8. Dashboard y Laboratorio IA | Gráficas del progreso, datasets, métricas reales y demos en vivo de los modelos. |
| 9. Pruebas y optimización | Pruebas integrales, e2e real, cabeceras de seguridad, carga diferida e informe SQA. |
| 10. Capa visual | Glassmorfismo, skeletons, pantallas de carga, logo, 3D y animaciones accesibles. |

### Qué tenemos actualmente

- **Estudiantes:** registro y autenticación.
- **Laboratorio:**
  - Terminal Linux virtual con 11 comandos: `mkdir`, `touch`, `ls`, `cd`, `pwd`, `rm`, `cp`, `mv`, `cat`, `clear` y `help`.
  - Sistema de archivos virtual persistente.
  - Explorador de archivos interactivo.
- **Inteligencia artificial:**
  - Tutor inteligente contextual.
  - Dos modelos entrenados.
- **Gamificación:**
  - 12 misiones educativas de dificultad progresiva, en 3 capítulos.
  - 2.000 XP base disponibles.
  - 6 niveles de aprendizaje.
  - 6 logros desbloqueables.
- **Seguimiento:**
  - Registro de intentos, errores, tiempos y solicitudes de ayuda.
  - Progreso individual de cada estudiante.
- **Calidad y rendimiento:**
  - 1.594 pruebas automatizadas aprobadas: backend 924, Machine Learning 214 (más 9 omitidas por artefactos v1 no versionados) y frontend 456. Hay además 1 fallo esperado y documentado del clasificador. Ver [informe-sqa.md](informe-sqa.md).
  - Motor educativo (sobre el conjunto de prueba independiente de 240 frases):
    - Exactitud del 95,4 %.
    - Exactitud del 98,5 % en las predicciones que el tutor acepta (el 85,4 %; en el resto se abstiene y pide aclaración).

    Fuente: `machine_learning/reports/educational_training_report.md`.

### Tecnologías utilizadas

| Área | Tecnologías |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS, Lucide y Xterm.js |
| Backend | Python, FastAPI y Pydantic |
| Base de datos | SQLite, SQLAlchemy y Alembic |
| Inteligencia artificial | Scikit-learn, Pandas, NumPy y Joblib |
| Algoritmos | Logistic Regression y Gradient Boosting Regressor |
| Procesamiento de lenguaje natural | TF-IDF |
| Seguridad | Argon2id, cookies HttpOnly y protección CSRF |

### Qué falta

Las diez fases están completadas. Quedan las recomendaciones del [informe SQA](informe-sqa.md): subir los contratos e informes de las Fases 1 a 6 que no están en el repositorio y reentrenar el modelo adaptativo con datos reales.

El detalle de cada fase está más abajo.

### Funcionamiento final esperado

El estudiante:
1. Inicia sesión y selecciona una misión.
2. Practica comandos de Linux en la terminal virtual, con la orientación del tutor inteligente.
3. Completa los objetivos y obtiene experiencia y bonificaciones adaptativas.
4. Mejora su posición en el ranking y consulta su progreso académico.

Hoy funciona todo este recorrido.

---

## Detalle por fases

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

## Fase 2: Datasets y preprocesamiento **[COMPLETADA]**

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

## Fase 3: Entrenamiento, evaluación e integración de modelos **[COMPLETADA]**

**Objetivos**
- **Motor educativo:** TF-IDF ajustado solo con train + Logistic Regression, elegido entre 24 configuraciones con `StratifiedGroupKFold(5)` por `group_id`; reglas de abstención (vacío, inválido, fuera de alcance, ambiguo, baja confianza) y catálogo de comandos.
- **Motor adaptativo:** Gradient Boosting Regressor elegido con `GroupKFold(5)` por `student_id`, con comparación A/B con y sin `ranking_percentile` (se excluye).
- Artefactos joblib en `trained_models/` con metadatos y verificación SHA-256.
- Backend: `GET /api/v1/ai/status`, `POST /api/v1/ai/educational/predict`, `POST /api/v1/ai/adaptive/predict`, `GET /api/v1/ai/metrics`. Contrato en [CONTRACT_PHASE3.md](CONTRACT_PHASE3.md).
- Script `scripts/train-models.ps1`.

**Criterios de aceptación (cumplidos)**
- **Motor educativo:** accuracy, F1 macro/ponderado y matriz de confusión sobre test, frente a baselines Dummy.
- **Motor adaptativo:** MAE, RMSE y R² frente a un DummyRegressor (mediana).
- **Ambos:** test no se usa para elegir hiperparámetros ni umbrales.
- Tests en verde: ML 140, backend 65, frontend 28. Reentrenar produce predicciones idénticas.

**Limitaciones conocidas:** el motor educativo tiene rendimiento modesto (F1 macro 0,45 en test) por el tamaño del dataset; el adaptativo se entrenó con datos **sintéticos** y empata con el baseline en MAE de validación cruzada. Ninguno tiene eficacia pedagógica demostrada.

## Fase 3.1: Optimización de los modelos **[COMPLETADA]**

**Objetivos**: dataset educativo v2 (1.200 frases, 666 bases), evaluación independiente congelada (300 + 134 OOD), abstención recalibrada, generador adaptativo v2 (3.581 filas, 340 estudiantes), selección adaptativa por RMSE, versionado de modelos con recuperación de la v1. Contrato: [CONTRACT_PHASE3_1.md](CONTRACT_PHASE3_1.md).

**Resultado**: ambos motores v2 cumplen los criterios de promoción y están activos; la v1 se recupera con `.\scripts\promote-model.ps1 -Model <motor> -Version 1.0.0`. Informe: [informe-fase-3-1.md](informe-fase-3-1.md).

## Fase 4: Laboratorio y terminal virtual **[COMPLETADA]**

**Objetivos**: terminal Xterm.js con editor de línea propio, motor de simulación de 11 comandos (`mkdir`, `touch`, `ls`, `cd`, `pwd`, `rm`, `cp`, `mv`, `cat`, `clear`, `help`), sistema de archivos virtual por sesión en SQLite, sesiones anónimas con token, historial estructurado, explorador sincronizado y API `/api/v1/lab/*`. Contrato: [CONTRACT_PHASE4.md](CONTRACT_PHASE4.md). Informe: [informe-fase-4.md](informe-fase-4.md).

**Criterios de aceptación (cumplidos)**: ningún comando se ejecuta en el SO real (test con análisis `ast` del código), las construcciones no soportadas devuelven mensajes educativos, el estado persiste tras recargar y tras reiniciar el backend, y la demostración de 15 comandos se verificó en el navegador.

## Fase 5: Tutor inteligente contextual **[COMPLETADA]**

**Objetivos**:
- Un tutor integrado en el laboratorio que clasifica con el motor educativo 2.0.0 y respeta su abstención.
- Extracción conservadora de parámetros, validación contra el VFS y diagnóstico de errores a partir del historial real.
- Ayuda rápida, inserción de comandos en la terminal sin ejecutarlos y API `/api/v1/lab/sessions/{id}/tutor/*`.

Contrato: [CONTRACT_PHASE5.md](CONTRACT_PHASE5.md). Informe: [informe-fase-5.md](informe-fase-5.md).

**Criterios de aceptación (cumplidos)**:
- El tutor no ejecuta ni modifica nada; un test comprueba que el VFS, el historial y el directorio actual quedan idénticos.
- No hay acceso cruzado entre sesiones.
- Se cubren las 10 intenciones con el modelo real.
- La demostración de 16 escenarios se verificó en el navegador.

Las misiones se implementarán en la Fase 6.

## Fase 5.1: Autenticación, estudiantes y migraciones **[COMPLETADA]**

**Objetivos**:
- Cuentas de estudiante con contraseñas Argon2id y sesiones de servidor en una cookie HttpOnly, con protección CSRF.
- Migraciones versionadas con Alembic.
- Un laboratorio personal por estudiante, con la opción de vincular el laboratorio de invitado.
- Páginas de acceso, registro y perfil.

Contrato: [CONTRACT_PHASE5_1.md](CONTRACT_PHASE5_1.md). Informe: [informe-fase-5-1.md](informe-fase-5-1.md).

**Criterios de aceptación (cumplidos)**:
- La base existente se migra sin perder datos (contenido idéntico antes y después).
- Aislamiento entre estudiantes: otro usuario recibe 404 en el laboratorio, el historial, los archivos y el tutor.
- El modo invitado sigue intacto.
- La demostración de 16 pasos se verificó con el backend y el frontend reales.

## Fase 6: Misiones educativas, XP, niveles y progreso **[COMPLETADA]**

**Objetivos**:
- Catálogo de 12 misiones en tres capítulos, con condiciones declarativas que se verifican sobre el sistema de archivos virtual y el historial del entorno.
- Un entorno de misión independiente por intento, distinto del laboratorio personal.
- Intentos, pistas, reinicios, abandono y expiración, con contadores de comandos, errores y ayudas.
- XP, niveles y logros calculados en el servidor y asociados a `users.id`.
- Progreso del estudiante y métricas por intento, sin ejecutar el modelo adaptativo (Fase 7).
- Tutor en modo misión, decidido por el backend: explica sin escribir la orden completa.

Contrato: [CONTRACT_PHASE6.md](CONTRACT_PHASE6.md). Informe: [informe-fase-6.md](informe-fase-6.md).

**Criterios de aceptación (cumplidos)**:
- El catálogo de 12 misiones se resuelve de punta a punta en tests.
- El XP no se duplica: unicidad en base de datos y actualización condicional, verificados con peticiones simultáneas.
- Los entornos de misión son independientes del laboratorio personal.
- El tutor en modo misión se decide en el backend.
- La demostración de 22 pasos se verificó con el backend y el frontend reales.

## Fase 6.1: Tutor consciente de misiones y bonificación por autonomía **[COMPLETADA]**

**Objetivos**:
- El tutor conoce la misión activa: sus objetivos pendientes, el sistema de archivos y los errores del estudiante.
- Distingue tres tipos de consulta, usando reglas deterministas junto con el clasificador existente:
  - conceptual, que no tiene coste;
  - contextual;
  - petición de solución.
- Pistas progresivas en tres niveles por objetivo (orientación, comando y sintaxis), sin dar nunca la orden completa.
- Antes de cualquier ayuda que haga perder el +5 % de autonomía se pide una confirmación. La XP base nunca cambia.
- La elegibilidad es por misión y no se recupera reiniciando ni abandonando. Se usa un presupuesto de errores en lugar de una proporción que se podía manipular.
- La ayuda se registra de forma atómica antes de entregarse, para que sea coherente con la recompensa aunque las peticiones lleguen a la vez.

Contrato: [CONTRACT_PHASE6_1.md](CONTRACT_PHASE6_1.md). Informe: [informe-fase-6-1.md](informe-fase-6-1.md).

**Criterios de aceptación (cumplidos)**: backend 1132 passed + 1 xfail conocido, ML 223, frontend 511; typecheck, lint, build y `pip check` correctos; demostración en el navegador verificada.

## Fase 7: Ranking y gamificación adaptativa **[COMPLETADA]**

**Objetivos**:
- Ranking competitivo entre estudiantes.
- Integración de Gradient Boosting para personalizar las bonificaciones según el rendimiento, las dificultades estimadas y la posición del estudiante, incentivando a quienes están en posiciones inferiores.
- Las bonificaciones se suman a la XP base mediante una política independiente del modelo (v1.0). El motivo `adaptive_bonus` se añadió al libro de XP con la migración 0004 (antes no estaba permitido).

**Paso previo**: verificar la compatibilidad entre los datos reales y los sintéticos con los que se entrenó el modelo. La Fase 6 ya calcula las características con datos reales e informa de las discrepancias:
- `accuracy` y `average_time_seconds` son aproximaciones.
- `progress_rate` usa otra escala: 12 misiones frente a 40.
- Falta definir la política para estudiantes sin historial.

Ver [informe-fase-6.md](informe-fase-6.md) §15.

Contrato: [CONTRACT_PHASE7.md](CONTRACT_PHASE7.md). Resuelto: reescalado a 40 misiones, recorte al rango sintético, prioridad del catálogo sin historial y aviso de variables fuera de distribución.

## Fase 8: Dashboard, analítica y Laboratorio IA **[COMPLETADA]**

**Objetivos**:
- Dashboard del estudiante con gráficas, estadísticas e indicadores de rendimiento.
- Página `/laboratorio-ia` con la visualización de los datasets, las métricas reales de los modelos y demostraciones del funcionamiento de la inteligencia artificial.

Contrato: [CONTRACT_PHASE8.md](CONTRACT_PHASE8.md).

## Fase 9: Pruebas y optimización final **[COMPLETADA]**

**Objetivos**:
- Pruebas integrales de extremo a extremo y corrección de los errores pendientes.
- Optimización del rendimiento y verificación de la seguridad.
- Documentación y demostración final.

Informe: [informe-sqa.md](informe-sqa.md). Smoke e2e de 22 verificaciones con servidor y modelos reales.

## Fase 10: Capa visual **[COMPLETADA]**

**Objetivos**:
- Glassmorfismo, skeletons, diseño responsivo y pantallas de carga.
- Logo propio de la página y favicon.
- Animaciones 3D y dinámicas que respetan `prefers-reduced-motion`.
- Botones y avisos unificados según la guía visual.

Ver [guía visual](design/visual-guide.md), sección «Fase 10».

## Fases 8.1 a 8.3: Docentes, clases y retos personalizados **[COMPLETADAS]**

**Objetivos**:
- Cuentas docentes autorizadas por un administrador; clases con código de invitación.
- Constructor de retos con entorno inicial, objetivos evaluados automáticamente, pistas, modos del tutor, fechas y versiones.
- Puntos y ranking propios de cada clase, bono de autonomía, bonificación adaptativa experimental y analítica del docente.

Contrato: [CONTRACT_PHASE8_X.md](CONTRACT_PHASE8_X.md). Propuesta: [propuesta-docentes.md](propuesta-docentes.md).

## Fase 8.4: Generador automático de retos **[COMPLETADA]**

**Objetivos**:
- El docente genera un reto largo y encadenado (hasta 14 objetivos) eligiendo tema, dificultad y duración, y lo revisa en el constructor antes de guardarlo.
- Generador local y determinista: no usa APIs externas de IA ni modelos nuevos. Cada reto generado se comprueba con el simulador real.

Contrato: [CONTRACT_PHASE8_4.md](CONTRACT_PHASE8_4.md).
