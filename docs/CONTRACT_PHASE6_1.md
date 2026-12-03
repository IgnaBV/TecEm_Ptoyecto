# Contrato de la Fase 6.1 (v2): tutor consciente de misiones y bonificación por autonomía

Versión 2 (2026-12-02). Sustituye a la v1. La v1 ya está implementada, así que esta versión indica **qué se conserva** y **qué cambia**. §0–§3 de la v1 siguen vigentes salvo donde esta versión dice otra cosa.

## 0. Alcance y reglas

- Solo afecta a entornos de misión (`lab_sessions.kind = 'mission'`).
  - Única excepción, ya implementada: las preguntas conceptuales sobre un comando (§3.6 bis de la v1, "¿para qué sirve X?") también se responden con reglas en el laboratorio libre.
- No se cambia nada de lo siguiente:
  - la XP base;
  - las bonificaciones por dificultad y por recuperación en el ranking;
  - el modelo Gradient Boosting;
  - el clasificador educativo;
  - las recompensas ya otorgadas.
- No se añaden dependencias, modelos ni APIs externas.
- El tutor nunca da órdenes completas que resuelvan un objetivo y nunca permite insertar comandos en modo misión.
  - Los textos de los objetivos (`description`) son visibles para el estudiante y pueden aparecer en las respuestas.
- Política adaptativa: `POLICY_VERSION` pasa a `"1.1"`. Las filas antiguas de `adaptive_rewards` conservan su versión.

### Se conserva de la v1

- Las tres categorías (`conceptual`, `contextual` y `solution_request`).
- `accept_assistance`.
- Los tipos de respuesta `mission_guidance`, `solution_guidance` y `assistance_confirmation`.
- `ASSISTED_KINDS = {hint, tutor_contextual, tutor_solution}`.
- La redacción de órdenes con `redact_full_commands`.
- Las preguntas conceptuales sobre comandos.
- El plan de solución con el formato "{concepto} para «{descripción}»".

## 1. Clasificación de asistencia (cambia §2 de la v1)

Es determinista y explicable. Se evalúa sobre el texto normalizado, en este orden:

1. **Negación de ayuda.** Frases como "no quiero que me des la solución", "no me digas la respuesta", "sin darme la solución" o "no me lo resuelvas" (una negación que afecta a solución, respuesta, comandos o pistas).
   - Se responde con una aclaración (`clarification`, `assistance = "conceptual"`): "De acuerdo, no te daré la solución. ¿Quieres saber qué hace un comando, cómo se escribe o qué significa un error?"
   - No penaliza.
2. **Preguntas de definición.**
   - "¿Qué es una misión?" y "¿qué es un objetivo?" → `conceptual`. La respuesta es una definición breve hecha con reglas.
   - "¿Qué significa este error?", "¿por qué falla?" o "¿por qué me da error?" → `conceptual`. Se responde como "explicar el último error" (§4), en su versión conceptual.
   - "¿Para qué sirve X?" y similares (ya implementado) → `conceptual`.
3. **`solution_request`.** Requiere una **petición explícita de resolver la misión entera**:
   - un verbo de petición (`dame`, `dime`, `escribe`, `pasame`, `muestrame`, `resuelve`, `resuelvel`, `haz`, `hazme`) combinado con:
     - `todos los` o `todas las` + `comandos`, `ordenes` o `pasos`, o bien
     - `la` o `esta mision`, `toda la mision` o `la solucion`;
   - o `(cual es|dame|dime) la (solucion|respuesta)`.
   - La palabra "solución" sola no basta: "¿cómo soluciono este error?" → `conceptual`.
4. **`contextual`.** Requiere una **referencia a avanzar en la misión**, no la mera mención de "misión" u "objetivo":
   - `(que|cual|cuales) (comando|orden|paso)(s)? (necesito|tengo que|debo|hay que|uso|me sirve)` combinado con (`objetivo`, `mision`, `cumplir`, `completar`, `terminar`, `pasar`, `siguiente` o un ordinal);
   - `que me falta (para|en)`, `siguiente paso`, `que (hago|tengo que hacer|debo hacer)( ahora| para| en| con)`;
   - `como (cumplo|completo|termino|paso|supero|hago|resuelvo) (el|este|la|esta|mi) (objetivo|mision|paso)`;
   - `(ayudame|ayuda) con (el|este|la|esta) (objetivo|mision)`, `estoy atascad`, `no se (como seguir|que hacer|como avanzar)`;
   - (`carpeta`, `archivo`, `directorio` o `ruta`) + (`exacta`, `que pide`, `del objetivo` o `de la mision`). Por ejemplo, "¿Cómo creo la carpeta exacta que pide el objetivo?".
5. **Modelo + operandos.** Si el modelo acepta una intención, los operandos se **resuelven a ruta absoluta** (directorio actual, `~` = HOME, `..`, `.`). Es `contextual` solo si se cumplen las dos condiciones:
   - la ruta resuelta coincide **exactamente** con la `path` o el `target` de una condición de un objetivo **pendiente**;
   - la intención **haría avanzar** ese tipo de condición:

     | Intención | Condiciones a las que hace avanzar |
     |---|---|
     | `crear_directorio` | `PathExists(directory)` |
     | `crear_archivo` | `PathExists(file/None)` |
     | `eliminar_archivo` | `PathAbsent` |
     | `mover_archivo` | `PathAbsent`, `PathExists`, `FileContentEquals` |
     | `copiar_archivo` | `PathExists`, `FileContentEquals` |
     | `cambiar_directorio` | `CwdIs`, `Visited`, `CommandSucceeded(cd)` |
     | `listar_directorio` | `CommandSucceeded(ls)` |
     | `leer_archivo` | `CommandSucceeded(cat)` |

     Se usan los nombres de intención reales del modelo; hay que comprobarlos en el código.
   - Que coincida solo el nombre final (basename) en otra ruta **no** cuenta: la respuesta es la normal, sin penalización.
6. **Incierto.** Si el texto menciona la misión (`mision`, `objetivo`, `solucion`, `respuesta` o `pista`), no encaja en ninguna regla anterior y el modelo se abstiene:
   - aclaración sin penalización: "¿Quieres saber qué hace un comando o quieres orientación para avanzar en un objetivo? La orientación sobre la misión cuenta como ayuda.";
   - `assistance = "conceptual"` y se registra `tutor_message`.
7. En cualquier otro caso se aplica el flujo normal (`conceptual`).

## 2. Progresión por objetivo (cambia §3.3 de la v1)

Cada objetivo tiene su propia progresión de tres niveles **dentro del intento activo**.

| Nivel | Contenido | Ejemplo |
|---|---|---|
| 1, orientación | Qué tipo de operación necesita, sin nombrar comandos ni dar la solución. Frase de propósito derivada de la condición. | "Para el objetivo «…» primero necesitas crear un espacio donde organizar tus archivos." |
| 2, comando | Los comandos candidatos que estén en `spec.commands`. | "El comando `mkdir` permite crear directorios." |
| 3, sintaxis | Sintaxis genérica (`spec.usage`) en `syntax`, más una explicación breve de los parámetros, sin los operandos de la misión. | `mkdir NOMBRE` · "Sustituye las palabras en MAYÚSCULAS por el nombre o la ruta que pide el objetivo." |

**Frases de propósito del nivel 1**, una por cada tipo de condición:

| Condición | Frase |
|---|---|
| directorio | "crear un espacio donde organizar tus archivos" |
| archivo | "crear un archivo nuevo en el lugar indicado" |
| `PathAbsent` | "hacer que un elemento deje de estar en ese lugar" |
| `FileContentEquals` | "conseguir un archivo con el contenido indicado" |
| `CwdIs` / `Visited` | "situarte en otra carpeta" |
| `CommandSucceeded(X)` | se usa el resumen del comando X, sin nombrarlo |

**Siguiente nivel:** `next = min(3, max(último_nivel_del_objetivo + 1, pistas_de_catálogo_reveladas, 1))`.
- Las pistas del catálogo son de la misión entera y siguen el mismo orden (concepto → comando → sintaxis).
  - El tutor arranca, como mínimo, en el nivel que el estudiante ya vio en el catálogo, así que no retrocede a un nivel menor.
  - El nivel 1 del tutor es específico del objetivo, por lo que aporta información nueva aunque la pista 1 del catálogo ya se haya visto.
  - Nunca salta por encima del nivel visto más uno.
- Un objetivo nuevo empieza en el nivel 1, o en el nivel del catálogo si este es mayor.
- En el nivel 3, una nueva petición repite el nivel 3 sin crear un evento nuevo.
- Solo se consideran objetivos pendientes. Si el objetivo elegido ya está cumplido, se usa el primer objetivo pendiente.

**Persistencia** (migración `0006_assistance_levels`): dos columnas anulables en `mission_help_events`:
- `objective_key VARCHAR(64)`;
- `assist_level INTEGER` con `CHECK` 1–3.

Índices únicos parciales:
- `uq_help_contextual_level` (`attempt_id`, `objective_key`, `assist_level`) `WHERE kind = 'tutor_contextual'`;
- `uq_help_solution` (`attempt_id`) `WHERE kind = 'tutor_solution'`.

Los eventos existentes quedan con `NULL`. El `downgrade` elimina los índices y las columnas y conserva todas las filas.
- Se niega de forma explícita, antes de ejecutar ningún DDL, si existen eventos `tutor_contextual` o `tutor_solution`.
- Motivo: `0005` también se niega en ese caso, y bajar en cadena dejaría el esquema a medias. La progresión sobrevive a recargas y cambios de dispositivo porque está en la base de datos.

`TutorResponse` recibe estos campos nuevos:
- `objective_key: str | None`;
- `objective_description: str | None`;
- `assistance_level: int | None` (1–3);
- `assistance_offer: bool = False` (§4).

## 3. Elegibilidad por misión y criterio de errores (cambia §5 de la v1)

### 3.1 Elegibilidad acumulada

Se calcula en `app/services/progress/autonomy.py`, que es la única fuente de verdad. Se deriva de los eventos y contadores existentes, sin tablas nuevas.

- `mission_assisted(db, user_id, mission_id)`: verdadero si existe algún evento de `ASSISTED_KINDS` en **cualquier intento no repetido** (`is_replay = false`) de ese usuario en esa misión.
  - Los intentos nunca se borran: abandonar, reiniciar o expirar no recupera la elegibilidad.
  - Las repeticiones no dan recompensa, así que no influyen.
- `mission_errors(db, user_id, mission_id)`: la suma de `commands_failed` de los intentos no repetidos de esa misión.
  - Reiniciar conserva los contadores; abandonar o expirar no borra los intentos.
- `error_budget(objectives_total) = max(2, objectives_total)`.
- `mission_commands(db, user_id, mission_id)`: la suma de `commands_total` de los intentos no repetidos. Es descriptiva.
- La **progresión** de ayuda (§2) es por intento; la **elegibilidad**, por misión.

### 3.2 Métrica elegida: presupuesto de errores, no proporción

La precisión convencional (`commands_success / commands_total`) **no cambia**. Sigue en las métricas del intento, en el progreso y en las características del modelo adaptativo. **Deja de usarse para la bonificación.**

Comparación con escenarios. Para A se usa el 80 %; para C, una misión de 2 objetivos con presupuesto 2.

| Escenario | A. Proporción actual (≥ 80 %) | B. Proporción con éxitos sin duplicados | C. Presupuesto de errores |
|---|---|---|---|
| Honesto, 4 órdenes y 1 error | 75 %: **pierde** (injusto) | 75 %: pierde | 1 ≤ 2: **gana** |
| 3 correctas y 5 errores, más 20 `pwd` | 82 %: **gana** (manipulable) | 44 %: pierde | 5 > 2: pierde |
| 5 errores más 15 `ls`/`cat` distintos | gana | 78 %: casi gana (manipulable) | pierde |
| Explora con muchos `ls`/`cat` y 1 error | gana | gana | gana |
| 5 errores, abandona y repite limpio | gana (por intento) | gana | **pierde** (por misión) |
| Solución alternativa válida | gana | gana | gana |

**Decisión.** El +5 % de autonomía exige las cuatro condiciones siguientes:
- (a) primera finalización recompensable;
- (b) `mission_assisted = false`;
- (c) `mission_errors ≤ error_budget`;
- (d) `mission_commands > 0`.

**Justificación:**
- Las órdenes correctas no suman nada, así que repetir `pwd`/`ls` no sirve para nada.
- Las consultas legítimas no penalizan.
- No se juzga si una orden válida "avanza" el objetivo, así que se aceptan soluciones alternativas.
- Los errores reales nunca se ocultan.

**Limitaciones:**
- Un error de escritura cuenta igual que un error conceptual.
- El presupuesto es fijo por número de objetivos.
- Una misión de 5 objetivos admite 5 errores.

Ambas cosas quedan documentadas.

### 3.3 Cambios en `adaptive_bonus`

- `performance_component` pasa a ser `autonomy_component(assisted, errors, budget, commands)`. Devuelve 0,05 si se cumplen (b), (c) y (d); si no, 0.
- `award` obtiene esos valores de `autonomy.py`; el frontend no los envía.
- `components` guarda además `"autonomy": {"assisted": ..., "errors": ..., "error_budget": ..., "commands": ...}`.
- `PERFORMANCE_MIN_ACCURACY` desaparece o queda sin uso. `TOTAL_CAP = 0.40` sigue aplicándose al total; los componentes suman como máximo el 50 % y el tope lo limita.
- Sin modelo cargado no hay bonificación adaptativa (`model_unavailable`), igual que ahora.

### 3.4 `AutonomyOut` (sustituye a la v1)

```
state: "available" | "in_progress" | "too_many_errors" | "assisted" | "unavailable" | "earned" | "not_earned" | "replay"
eligible: bool          # not mission_assisted
assisted: bool
errors: int             # mission_errors
error_budget: int
commands_evaluated: int # mission_commands
bonus_pct: float        # adaptive_bonus.PERFORMANCE_BONUS
policy_active: bool     # predictor adaptativo cargado
```

El estado se resuelve en este orden:
1. `replay`.
2. Si el intento está completado: `earned` si su `adaptive_rewards` tiene un componente de autonomía mayor que 0; si no, `not_earned`.
3. `unavailable`, si `not policy_active`.
4. `assisted`.
5. `too_many_errors`.
6. `available`, si `commands_evaluated == 0`.
7. `in_progress`.

Lo calcula el backend; nunca se muestra la bonificación como garantizada.

## 4. Diagnóstico de errores y ayuda rápida en misión

- **`explain-error`** siempre devuelve la explicación **conceptual**, que no penaliza y registra `tutor_explain_error`.
  - Si la orden fallida se relaciona con un objetivo pendiente, la respuesta lleva `assistance_offer = true`. Hay relación si su ruta resuelta coincide con una `path` o un `target` pendiente, o si su comando está entre los candidatos de un objetivo pendiente.
  - Además, se añade una nota:
    - si el estudiante sigue siendo elegible: "Puedo orientarte sobre cómo avanzar en el objetivo. Si la recibes, dejarás de ser elegible para la bonificación por autonomía del 5 %.";
    - si no: "Puedo orientarte sobre cómo avanzar en el objetivo."
- `TutorExplainErrorRequest` recibe `accept_assistance: bool = False`. Con `true` y una relación detectada, devuelve la explicación más la orientación del objetivo en su siguiente nivel (§2): `response_type = "mission_guidance"`, conservando `diagnosis`.
  - Se registra `tutor_contextual` con `objective_key` y `assist_level`.
- **Ayuda rápida (`topic`):** muestra el registro de comandos y las carpetas visibles. No revela objetivos, así que sigue siendo conceptual. Queda documentado y no cambia.

## 5. Confirmación y textos (cambia §3.5 de la v1)

**Confirmación** (`assistance_confirmation`), solo si `eligible` (por misión):
- título: "¿Quieres ayuda con la misión?";
- mensaje: "Esta ayuda te orientará directamente sobre la misión. Si decides recibirla, dejarás de ser elegible para la bonificación por autonomía del 5 %. Tu XP base y las demás bonificaciones no se verán afectadas.";
- botones del frontend: **"Recibir ayuda"** y **"Continuar por mi cuenta"**.

**Si ya no es elegible**, no se pide confirmación y se añade la nota: "Has utilizado asistencia en esta misión. Puedes seguir aprendiendo y obtener toda la experiencia base." Sustituye a `ALREADY_ASSISTED_NOTE`.

**Pistas del catálogo:** `POST …/missions/attempts/{id}/hint` acepta el cuerpo opcional `{"accept_assistance": bool}`, con `false` por defecto.
- Si el estudiante es elegible, quedan pistas y no se acepta: **409** con `detail = {"code": "assistance_confirmation_required", "message": "Esta pista te orientará directamente sobre la misión. …"}`, sin evento. Es el mismo formato `detail` que usan los demás errores de misiones.
- Si no es elegible, ya se revelaron las 3 pistas o el intento es una repetición, no se pide confirmación.
- Registrar una pista actualiza `last_activity_at` del intento.

**Cancelar o aclarar** no registra nada.

## 6. Integridad transaccional

`help_events.claim_assistance(db, attempt_id, kind, *, objective_key=None, assist_level=None, hint_level=None) -> Literal["recorded", "duplicate", "inactive"]`. Es la única vía para registrar `ASSISTED_KINDS` (tutor y pistas). En una sola transacción:

1. `UPDATE mission_attempts SET last_activity_at = now WHERE id = :id AND status = 'active'`. Si `rowcount == 0`, hace `rollback` y devuelve `"inactive"`.
2. `INSERT` del evento en un savepoint. Si hay un `IntegrityError` (unicidad), devuelve `"duplicate"`.
3. `commit`.

**Regla:** la orientación penalizable se calcula antes (es pura), pero **solo se entrega si el registro devuelve `recorded` o `duplicate`**.
- Si devuelve `inactive`, el endpoint responde **409** `{"code": "attempt_not_active", …}`. Para el tutor sigue el mismo formato de error que el resto de la API de misiones.

**Por qué es consistente:** la finalización (`validate`) hace su `UPDATE` condicional y después calcula la recompensa dentro de la misma transacción de escritura. SQLite con pysqlite solo admite un escritor, y `BEGIN` se emite en el primer DML. Por tanto:
- si el registro se confirma antes, la finalización lo ve;
- si la finalización se confirma antes, el registro devuelve `inactive` y no se entrega nada.

**Duplicados y reintentos:**
- Las confirmaciones duplicadas o los reintentos HTTP del mismo nivel dan `duplicate`: el mismo contenido y sin un segundo evento.
- Dos peticiones simultáneas calculan el mismo nivel y una de ellas gana.
- Un objetivo que se cumple mientras se responde no causa inconsistencia: el evento queda registrado y el intento sigue activo.

`record_help` (eventos no penalizables) sigue como está.

**Intento ya cerrado:** cuando el intento está abandonado o completado, su entorno ya está archivado. Las peticiones al tutor reciben **404** `lab_session_not_found` antes de llegar al registro, el mismo comportamiento que tiene el laboratorio desde la Fase 6. El 409 `attempt_not_active` cubre la carrera en la que el intento se cierra mientras se procesa la petición. En ambos casos no se entrega orientación ni se registra ningún evento.

## 7. Frontend

**Tutor**
- La confirmación usa los botones "Recibir ayuda" y "Continuar por mi cuenta".
- `mission_guidance` muestra "Objetivo: «{objective_description}» · Nivel {n} de 3 ({Orientación|Comando|Sintaxis})" y, en el nivel 3, la sintaxis.
- `explain-error` con `assistance_offer` muestra el botón **"Ver cómo avanzar"**:
  - si el estudiante es elegible, el aviso está en la nota que ya envía el backend;
  - el botón repite `explain-error` con `accept_assistance: true`.
- 409 `attempt_not_active` → el mensaje "Este intento ya no está activo." y se refresca el intento.

**Pistas**
- Si `autonomy.eligible` y el intento no es repetición, al pulsar "Pedir pista" aparece primero un diálogo de confirmación (componente existente) con el mismo texto de §5 y los mismos botones. Después se envía `accept_assistance: true`.
- Si llega un 409 `assistance_confirmation_required`, se muestra ese diálogo.
- La lista de pistas muestra "Pista {n} de 3 · {Orientación|Comando|Sintaxis}".
- Tras recibir una pista aparece el texto "Tu XP base no cambia."

**Sección de autonomía** (`state`), oculta en `replay`.

Texto fijo: "La consigues si completas la misión por primera vez sin pistas ni ayuda del tutor sobre la misión y sin superar el límite de errores. Preguntar qué hace un comando no cuenta."

| `state` | Texto |
|---|---|
| `available` | "Disponible: aún no hay órdenes para evaluar." |
| `in_progress` | "En progreso: {errors} de {error_budget} errores permitidos. Se confirma al completar la misión." |
| `too_many_errors` | "Precisión insuficiente: {errors} errores (máximo {error_budget}). Tu XP base no cambia." |
| `assisted` | "Asistencia utilizada en esta misión. Puedes seguir aprendiendo y obtener toda la experiencia base." |
| `unavailable` | "No disponible con la política de recompensas actual." |
| `earned` | "Obtenida al completar la misión." |
| `not_earned` | "No obtenida en esta misión." |

**Otros textos**
- `AdaptivePanel` y `MissionSummaryDialog`: el texto del componente de rendimiento pasa a "Autonomía: +5 % si completas la misión sin ayuda sobre ella y sin superar el límite de errores."
- No se añaden paneles ni animaciones nuevos. Se usan los tokens existentes.

## 8. Pruebas obligatorias

Las de la sección 12 del encargo. Los subagentes las cubren por área y el agente de QA añade las de concurrencia y las adversarias. El fallo esperado conocido (`test_tutor_real_model`) sigue siendo el único xfail.

## 9. Responsabilidades (sin archivos compartidos al mismo tiempo)

| Agente | Archivos |
|---|---|
| Persistencia y gamificación (P) | `alembic/versions/0006_*`, `models/mission.py`, `services/progress/{help_events,performance,adaptive_bonus,autonomy}.py`, `services/missions/{lifecycle,presenter}.py`, `schemas/missions.py`, `api/v1/endpoints/missions.py` y sus pruebas |
| Tutoría (T), después de P | `services/tutor/*`, `schemas/tutor.py`, `api/v1/endpoints/tutor.py` y las pruebas del tutor |
| Frontend (F), en paralelo con P | `frontend/` |
| QA, al final | solo archivos nuevos `tests/test_phase6_1_*.py`; los defectos se reportan, no se corrigen |
