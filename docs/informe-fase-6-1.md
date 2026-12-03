# Informe de la Fase 6.1: tutor consciente de misiones y bonificación por autonomía

Fecha: 2026-12-02. Contrato: [CONTRACT_PHASE6_1.md](CONTRACT_PHASE6_1.md) (v2).

## 1. Estado inicial

- El tutor no sabía qué misión estaba haciendo el estudiante. Solo distinguía entre el laboratorio libre y el modo misión. En modo misión ocultaba la orden completa, pero respondía "Este es el comando que necesitas" sin conocer el objetivo.
- Pedir ayuda al tutor nunca afectaba a la recompensa. El +5 % de "rendimiento" de la política adaptativa (Fase 7) solo se perdía con el botón de pista, y exigía al menos un 80 % de órdenes correctas **dentro del intento**.
- Tras la v1 de esta fase (clasificación por palabras clave, confirmación previa y eventos `tutor_contextual`/`tutor_solution`), la revisión detectó estos problemas:
  - la progresión de ayuda era global, no por objetivo;
  - la elegibilidad era por intento: bastaba con abandonar para recuperarla;
  - la precisión se podía inflar con `pwd`/`ls`;
  - había demasiados falsos positivos de palabras sueltas;
  - existía una carrera entre la ayuda y la finalización.
- La demo de la v1 sacó a la luz dos fallos más:
  - "¿Para qué sirve cd?" no se respondía, porque el modelo se abstiene;
  - la hoja del tutor quedaba tapada por la barra lateral en pantallas anchas.

## 2. Ajustes al contrato (v1 → v2)

| Tema | v1 | v2 |
|---|---|---|
| Clasificación | Bastaba una palabra suelta ("misión", "objetivo", "solución") | Hace falta una petición explícita de avanzar o de resolver; se tratan negaciones, definiciones e incertidumbre; los operandos se resuelven a ruta absoluta |
| Pistas del tutor | 2 niveles con un contador global | 3 niveles **por objetivo**, coordinados con las pistas del catálogo |
| Elegibilidad | Por intento | **Por misión**: todos los intentos anteriores a la primera finalización |
| Criterio del +5 % | Precisión ≥ 80 % del intento | **Presupuesto de errores** de la misión, `max(2, nº objetivos)` |
| Registro | Después de responder | Registro atómico condicionado a que el intento siga activo, **antes** de entregar la ayuda |
| Explicar error | Siempre conceptual | Conceptual, más una oferta de ayuda contextual que hay que confirmar |
| Pistas del catálogo | Sin confirmación | 409 `assistance_confirmation_required` mientras el estudiante sea elegible |

## 3. Reparto entre subagentes (Haiku 5.5)

Todos los subagentes usaron el modelo Haiku 5.5. El arquitecto (este informe) definió los contratos, revisó el código, tomó las decisiones de integración y ejecutó la validación y la demo.

| Agente | Responsabilidad | Archivos |
|---|---|---|
| Persistencia y gamificación | Migración `0006`, `claim_assistance`, `autonomy.py`, política 1.1, `AutonomyOut`, confirmación de las pistas | `models/mission.py`, `alembic/0006`, `services/progress/*`, `services/missions/{lifecycle,presenter}.py`, `schemas/missions.py`, `endpoints/missions.py` |
| Tutoría | Clasificación, contexto, progresión, diagnóstico consciente de la misión, uso del registro | `services/tutor/*`, `schemas/tutor.py`, `endpoints/tutor.py` |
| Frontend | Confirmaciones, niveles, "Ver cómo avanzar", diálogo de pista, estados de autonomía | `frontend/src/**` |
| QA y seguridad | Pruebas HTTP adversarias y de concurrencia | `tests/test_phase6_1_*.py` (solo archivos nuevos) |
| Correcciones puntuales | Hoja del tutor en un *portal*, preguntas "¿para qué sirve X?", frases del nivel 1, texto del aviso | Archivos concretos, sin solaparse |

Orden de trabajo:
1. Persistencia y frontend, en paralelo.
2. Tutoría, que depende de las funciones de persistencia.
3. QA.

En ningún momento hubo dos agentes escribiendo los mismos archivos a la vez.

## 4. Estrategia de clasificación

Es determinista y explicable (`services/tutor/assistance.py`). No se ha entrenado ningún modelo nuevo. El orden de evaluación es:

1. Negación de ayuda ("no quiero que me des la solución") → aclaración, sin coste.
2. Definiciones ("¿qué es una misión?", "¿qué significa este error?", "¿para qué sirve X?") → `conceptual`.
3. `solution_request`: un verbo de petición más "todos los comandos", "la misión" o "la solución".
4. `contextual`: una referencia a avanzar ("qué comando necesito para cumplir…", "qué me falta para…", "la carpeta exacta que pide el objetivo").
5. Modelo educativo + operandos:
   - es `contextual` solo si la **ruta absoluta resuelta** coincide con la ruta de una condición pendiente **y** la intención hace avanzar ese tipo de condición;
   - el mismo nombre en otra ruta no cuenta.
6. Incierto (menciona la misión, pero no hay intención clara) → aclaración, sin coste.

**Ejemplos del encargo verificados con pruebas:**

| Consulta | Clasificación |
|---|---|
| "¿Qué es una misión?" | conceptual |
| "¿Para qué sirve mkdir?" | conceptual |
| "¿Cómo se utiliza cp?" | conceptual |
| "¿Qué significa este error?" | conceptual |
| "¿Qué comando necesito para cumplir el primer objetivo?" | contextual |
| "¿Qué me falta para terminar esta misión?" | contextual |
| "¿Cómo creo la carpeta exacta que pide el objetivo?" | contextual |
| "Dame todos los comandos…" | solution_request |
| "Resuelve toda la misión por mí" | solution_request |
| "No quiero que me des la solución" | aclaración |

## 5. Pistas progresivas

Cada objetivo tiene su propia progresión en tres niveles:

| Nivel | Contenido |
|---|---|
| 1, orientación | Qué tipo de operación hace falta, sin nombrar el comando |
| 2, comando | Los comandos candidatos de la misión |
| 3, sintaxis | La sintaxis genérica y cómo sustituir los parámetros |

**Siguiente nivel:** `min(3, max(último_nivel_del_objetivo + 1, pistas_del_catálogo_reveladas, 1))`.
- Otro objetivo empieza desde abajo.
- Si el catálogo ya enseñó un nivel, el tutor no baja de él.
- Nunca se dan órdenes completas ni se permite insertar comandos.
- La progresión se guarda en la base de datos (`objective_key` y `assist_level`), así que se conserva al recargar o al cambiar de dispositivo.
- Una petición repetida en el nivel 3 no genera un evento nuevo.

## 6. Elegibilidad por misión

`services/progress/autonomy.py` es la única fuente de verdad y se basa en los eventos y contadores que ya existían:
- `mission_assisted`: existe algún evento `hint`, `tutor_contextual` o `tutor_solution` en cualquier intento no repetido de esa misión.
- `mission_errors`: la suma de `commands_failed` de esos mismos intentos.

Comportamiento comprobado con pruebas:
- Recargar o cambiar de dispositivo conserva la elegibilidad.
- Reiniciar conserva los errores y la ayuda recibida.
- Abandonar, expirar y empezar de nuevo no recupera nada.
- Repetir una misión completada no da recompensa.

Se distinguen dos ámbitos:
- la **progresión** de ayuda es por intento;
- la **elegibilidad** es por misión.

## 7. Métrica para el +5 %: presupuesto de errores

La precisión convencional (`commands_success / commands_total`) **no cambia**: sigue en el progreso y en las características del modelo adaptativo. Para la bonificación se usa un criterio distinto. Tabla comparativa (misión de 2 objetivos):

| Escenario | Proporción ≥ 80 % | Éxitos sin duplicados | **Presupuesto de errores (elegido)** |
|---|---|---|---|
| Honesto: 4 órdenes, 1 error | Pierde (75 %) | Pierde | **Gana** |
| 3 correctas y 5 errores, más 20 `pwd` | **Gana** (manipulable) | Pierde | Pierde |
| 5 errores más 15 consultas distintas | Gana | Casi gana | Pierde |
| Exploración legítima con 1 error | Gana | Gana | Gana |
| Errores, abandono y repetición limpia | Gana | Gana | **Pierde** |

**Fórmula:** el +5 % exige las cuatro condiciones siguientes:
- primera finalización;
- `mission_assisted = false`;
- `mission_errors ≤ max(2, nº de objetivos)`;
- al menos una orden ejecutada.

**Justificación:** los éxitos no suman, así que repetir órdenes no sirve. Las consultas legítimas no penalizan, las soluciones alternativas son válidas y los errores reales no se ocultan.

**Limitaciones:**
- Un error de escritura cuenta igual que un error conceptual.
- El presupuesto es fijo por número de objetivos.

## 8. Decisiones técnicas

- **Sin tablas nuevas.** La elegibilidad se deriva de `mission_help_events` y `mission_attempts`.
- **`POLICY_VERSION` 1.1.** Las filas 1.0 de `adaptive_rewards` no se tocan y se siguen leyendo correctamente.
- **Tope global.** `TOTAL_CAP = 40 %` sigue limitando la suma: dificultad 25 % + recuperación 20 % + autonomía 5 %.
- **Intento cerrado.** Tras abandonar o completar, el entorno de la misión se archiva. El tutor responde 404 `lab_session_not_found`, el comportamiento existente desde la Fase 6. El 409 `attempt_not_active` cubre la carrera en la que el intento se cierra durante la petición. En ninguno de los dos casos se entrega orientación ni se registra un evento.
- **Hoja del tutor.** Se renderiza mediante un *portal* en `document.body`. Antes la animación de la página creaba un contexto de apilamiento que dejaba la barra lateral por encima y bloqueaba los botones.

## 9. Mecanismos contra la manipulación

- El frontend nunca envía métricas: todo se calcula en el backend.
- Los éxitos repetidos no cuentan para la bonificación.
- Los errores y las ayudas se acumulan en todos los intentos no repetidos de la misión.
- Las pistas y la ayuda contextual exigen confirmación en el servidor (`accept_assistance`). Sin ella no se registra nada.
- Las repeticiones no pagan.

## 10. Integridad transaccional

`help_events.claim_assistance` es la única forma de registrar ayuda penalizable. En una sola transacción:
1. ejecuta `UPDATE … WHERE status = 'active'`;
2. inserta el evento en un savepoint;
3. hace `commit`.

Si el resultado es `inactive`, se responde 409 y no se entrega nada. La finalización (`validate`) hace su `UPDATE` condicional y después calcula la recompensa en la misma transacción de escritura. Como SQLite solo admite un escritor, si la ayuda llega primero la recompensa la ve, y si llega después se rechaza. Los índices únicos parciales hacen que las confirmaciones duplicadas y los reintentos no generen eventos repetidos.

Probado con hilos:
- ayuda y validación simultáneas, 20 iteraciones por ejecución: nunca se entregó orientación con un +5 % concedido;
- confirmaciones duplicadas;
- pistas concurrentes;
- validaciones simultáneas.

## 11. Base de datos

- **`0005_mission_assistance`:** amplía el `CHECK` de `mission_help_events.kind`.
- **`0006_assistance_levels`:** añade las columnas `objective_key` y `assist_level` (con `CHECK` 1–3) y los índices únicos parciales `uq_help_contextual_level` y `uq_help_solution`.
  - Los dos `downgrade` se niegan de forma explícita si hay eventos nuevos, para no dejar el esquema a medias. Nunca borran filas.
- **Base de datos real:** migrada automáticamente al arrancar, con copias previas en `backend/data/backups/` (`…pre-0005…` y `…pre-0006…`). Comprobé el número de filas por tabla antes y después de cada migración (idéntico), `foreign_key_check` (vacío) e `integrity_check` (`ok`).

## 12. Archivos

**Nuevos:**
- Backend:
  - `alembic/versions/0005_mission_assistance.py`, `0006_assistance_levels.py`
  - `app/services/progress/autonomy.py`
  - `app/services/tutor/assistance.py`, `mission_context.py`
- Pruebas del backend:
  - `test_migration_0005.py`, `test_migration_0006.py`
  - `test_missions_autonomy_v2.py`
  - `test_tutor_mission_assistance.py`, `test_tutor_mission_v2.py`
  - `test_phase6_1_http_adversarial.py`, `test_phase6_1_concurrency.py`
- Frontend: `MissionPanel.test.tsx`, `TutorSheet.test.tsx`
- Documentación: `docs/CONTRACT_PHASE6_1.md` y este informe.

**Modificados:**
- Backend:
  - `endpoints/{missions,tutor}.py`
  - `models/mission.py`
  - `schemas/{missions,tutor}.py`
  - `services/missions/{lifecycle,presenter}.py`
  - `services/progress/{adaptive_bonus,help_events,performance}.py`
  - `services/tutor/{interpretation,responses,service}.py`
  - las pruebas afectadas por el cambio de API: `test_migrations`, `test_missions_api`, `test_missions_lifecycle`, `test_phase7_ranking_adaptive`, `test_tutor_service`
- Frontend:
  - tipos, servicios y hooks del tutor y de misiones
  - `TutorMessageView`, `TutorPanel`, `TutorSheet`, `tutorLabels`
  - `MissionPanel`, `MissionConfirmDialog`, `MissionSummaryDialog`, `AdaptivePanel`
  - `MisionActivaPage`
  - *fixtures* y pruebas

## 13. Resultados reales

Ejecución final del 2026-12-02, con todas las correcciones aplicadas:

| Suite | Resultado |
|---|---|
| Backend (`pytest -q`) | **1132 passed, 1 xfailed**. El xfail es el fallo conocido del clasificador educativo (`test_tutor_real_model`); no hay ninguno nuevo |
| `pip check` | No broken requirements found |
| Machine learning | **223 passed** |
| Frontend (`vitest run`) | **511 passed** (42 archivos) |
| Typecheck, lint (oxlint) y build | OK (código de salida 0) |

Punto de partida antes de la Fase 6.1: backend 925 + 1 xfail, frontend 431. El agente de QA ejecutó la suite completa dos veces seguidas, sin fallos intermitentes. Las dos pruebas que había marcado como xfail estricto (404 frente a 409 tras cerrar el intento) se convirtieron en pruebas normales del comportamiento decidido (§8).

**Demo en el navegador**, con las cuentas demo locales y los servidores de desarrollo:
- Tutor:
  - Las preguntas conceptuales no tienen coste.
  - La confirmación previa aparece, y al cancelar no se registra ningún evento.
  - Las preguntas sobre el primer objetivo avanzan del nivel 1 al 2 y al 3; el segundo objetivo vuelve a empezar en el nivel 1.
  - El plan de solución no incluye comandos.
  - La negación se responde con una aclaración.
- "Ver cómo avanzar" en la explicación de un error:
  - aparece solo si el error está relacionado con un objetivo pendiente;
  - al pulsarlo, la ayuda queda registrada y el panel pasa a "Asistencia utilizada".
- Pistas:
  - cuando el estudiante deja de ser elegible, la pista ya no pide confirmación;
  - tras la pista aparece "Tu XP base no cambia.".

## 14. Limitaciones y riesgos

- La clasificación por reglas no cubre todas las paráfrasis: una frase rara puede quedar como `conceptual` o pedir una aclaración. Se ha preferido el error conservador, que no penaliza.
- "¿Qué hago?" a secas se considera contextual. "¿Qué hago con este error?" no.
- El presupuesto de errores no distingue tipos de error.
- Sin el modelo adaptativo cargado no hay bonificación adaptativa (estado "No disponible"), igual que antes.
- Repetir `validate` sobre un intento ya completado vuelve a mostrar el resumen con la XP. En la base de datos solo hay una fila de XP, así que no se paga dos veces. Comportamiento heredado.
- `tests/test_lab_api.py::_count_sessions` cuenta también las sesiones de usuario. Es una fragilidad heredada que se evita gracias al orden de los archivos de prueba.
- El fallo conocido del clasificador educativo ("lo que hay aquí" se clasifica como `limpiar_terminal`) sigue documentado como el único xfail.
