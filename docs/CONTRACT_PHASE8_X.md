# Contrato de las Fases 8.1 a 8.3: docentes, clases y retos personalizados

Origen: [propuesta del módulo de docentes](propuesta-docentes.md). Rama: `lucas`.

| Fase | Alcance |
|---|---|
| 8.1 | Cuentas docentes, clases y códigos de invitación |
| 8.2 | Constructor de retos, versiones, vista previa y evaluación automática |
| 8.3 | Puntos y ranking por clase, bonificaciones y analítica del docente |

## 1. Principios

- Los puntos de clase **no** modifican la XP global ni el ranking global (Fase 7).
- El servidor calcula siempre puntos, objetivos y bonificaciones. El cliente solo los muestra.
- Ninguna respuesta incluye correos ni ids internos de usuario: solo `username` y `display_name`.
- Fuera de una clase todo responde **404** (no se revela que exista).

## 2. Roles y cuentas docentes

Roles de `users.role`: `STUDENT`, `TEACHER`, `ADMIN`.

- Un estudiante solicita la cuenta docente (`POST /teachers/request`, una solicitud por usuario).
- Un administrador la aprueba o la rechaza. Aprobar cambia el rol a `TEACHER`.
- El primer administrador se crea en el servidor: `.\scripts\set-role.ps1 <usuario> ADMIN` (CLI `python -m app.database.roles`).
- Un administrador tiene acceso de docente a cualquier clase.

## 3. Clases e invitaciones

- Al crear una clase se genera un código de 8 caracteres de un alfabeto sin caracteres ambiguos.
- `invite_enabled` permite cerrar la inscripción; regenerar el código invalida el anterior.
- El docente de la clase no puede inscribirse en ella. Inscribirse dos veces da 409 `already_member`.
- Quitar a un estudiante o salir de la clase marca la inscripción como `removed`. Los puntos se conservan si vuelve.
- Una clase `archived` deja de ser visible para los estudiantes.

## 4. Retos y versiones

La especificación de un reto (`spec`) incluye:

- `title`, `description`, `instructions` y `learning_goals`.
- `difficulty` de 1 a 5 y `base_points` de 10 a 1000.
- `initial_fs`: hasta 60 entradas dentro de `/home/estudiante`, con profundidad máxima de 10 y contenido de hasta 4000 caracteres. Las carpetas intermedias se crean solas.
- `objectives`: hasta 15, cada uno con 1 a 6 condiciones del motor declarativo: `path_exists`, `path_absent`, `file_content_equals`, `cwd_is`, `command_succeeded` y `visited`.
- `hints`: hasta 5 pistas progresivas.
- `assistance`:
  - `tutor`: `full`, `conceptual` u `off`.
  - `autonomy_bonus_pct`: de 0 a 30.

El calendario es opcional y admite `opens_at`, `due_at`, `max_attempts` (1 a 50) y `time_limit_minutes` (5 a 480).

Versiones:

- Crear un reto genera la v1 como borrador.
- Editar un borrador lo modifica en el mismo sitio.
- Editar un reto publicado crea una versión nueva. Los estudiantes siguen viendo la versión publicada hasta que el docente vuelve a publicar.
- Las versiones son inmutables una vez publicadas. Los intentos guardan la versión con la que empezaron.

Desviación de la propuesta:

- Las invitaciones viven en `classes.invite_code` y `invite_enabled`, sin tabla `class_invitations`.
- Los objetivos viven dentro de `challenge_versions.spec`, sin tabla `challenge_objectives`, para que cada versión sea autocontenida.

## 5. Intentos y evaluación automática

- Cada intento tiene su propio entorno (`lab_sessions.kind = 'challenge'`). La API del laboratorio libre lo rechaza con 409 `mission_environment`.
- Solo puede haber un intento activo por estudiante y reto (índice único parcial).
- Por intento se registran:
  - órdenes totales, correctas y fallidas, errores de sintaxis y operaciones inválidas;
  - los comandos fallidos más frecuentes;
  - los objetivos cumplidos;
  - las pistas usadas y las consultas al tutor;
  - el tiempo empleado.
- Los objetivos se evalúan tras cada orden. Validar con todos los objetivos cumplidos completa el intento y archiva su entorno.
- Un intento caduca por inactividad o al agotar `time_limit_minutes`.
- La vista previa del docente (`preview: true`) usa la última versión, aunque sea borrador, y nunca otorga puntos.

## 6. Puntos de clase

- Los puntos se dan solo en la **primera** finalización de cada reto. Repetirlo después es práctica y no suma.
- Las claves de operación (`{motivo}:{clase}:{usuario}:{reto}`) son únicas: una validación concurrente no duplica puntos.
- Bono de autonomía: `base_points × autonomy_bonus_pct` si el intento no usó pistas ni tutor.

## 7. Tutor en los retos

| Modo | Comportamiento |
|---|---|
| `full` | Política del laboratorio libre: puede mostrar órdenes concretas |
| `conceptual` | Política de misión: explica conceptos sin revelar la orden |
| `off` | 403 `tutor_disabled`; el frontend oculta el botón |

Cada consulta al tutor cuenta en el intento: aparece en la analítica y cancela el bono de autonomía.

## 8. Bonificación adaptativa, ranking y analítica

- Bonificación adaptativa: es experimental y se activa por clase. Usa el modelo Gradient Boosting de la Fase 7 (política 1.1) con las características calculadas desde el historial de la clase.
  - Nunca resta puntos.
  - Si el modelo no está disponible, el bono vale 0 y el resto funciona.
- Ranking por clase: ordena por puntos de clase con posiciones de competición (los empates comparten puesto).
- Analítica (solo docente):
  - estudiantes activos en los últimos 7 días;
  - tasa de finalización y tasa de acierto;
  - intentos y tiempo medio;
  - pistas y consultas al tutor;
  - comandos con más errores;
  - distribución de puntos y puntos por día;
  - rendimiento por reto, con el objetivo más difícil;
  - progreso por estudiante, con la marca `needs_support`: acierto menor del 50 % con al menos 5 órdenes, o 2 o más retos sin terminar.

Migración `0007_classes_challenges`:

- Añade el rol `TEACHER`, el tipo de entorno `challenge` y 7 tablas.
- La bajada se niega si hay docentes, clases o entornos de reto.
- Desde esta fase, en SQLite una bajada encadenada se ejecuta en una sola transacción: si una revisión se niega, se deshace todo.

## 9. API (`/api/v1`)

Las mutaciones exigen la cabecera `X-CSRF-Token`.

| Método y ruta | Quién |
|---|---|
| `GET /teachers/me` · `POST /teachers/request` | cualquier cuenta |
| `GET /admin/teacher-requests` · `POST /admin/teacher-requests/{id}/approve\|reject` | admin |
| `GET /classes` · `POST /classes` (docente) · `POST /classes/join` | cuenta |
| `GET /classes/meta` | cuenta (opciones del constructor) |
| `GET /classes/{id}` · `GET /classes/{id}/ranking` | miembro o docente |
| `PATCH /classes/{id}` · `POST /classes/{id}/invite-code` · `POST /classes/{id}/members/{username}/remove` | docente |
| `GET /classes/{id}/analytics` | docente |
| `POST /classes/{id}/leave` | estudiante |
| `POST /classes/{id}/challenges` · `PATCH /classes/{id}/challenges/{cid}` · `POST …/{cid}/publish\|archive` | docente |
| `GET /classes/{id}/challenges/{cid}` | miembro (sin condiciones ni `spec`) o docente |
| `POST /classes/{id}/challenges/{cid}/start` | miembro; el docente siempre en vista previa |
| `GET /challenge-attempts/{aid}` · `POST …/execute\|hint\|validate\|abandon` | dueño del intento |

Códigos de error:

| Código | HTTP |
|---|---|
| `teacher_required`, `admin_required`, `tutor_disabled` | 403 |
| `class_not_found`, `invalid_invite`, `challenge_not_found`, `attempt_not_found` | 404 |
| `already_member`, `challenge_closed`, `attempts_exhausted`, `active_attempt_exists`, `attempt_not_active`, `teacher_request_exists` | 409 |
| `invalid_challenge` | 422 |

## 10. Frontend

| Ruta | Contenido |
|---|---|
| `/clases` | Unirse con código, crear clase (docente), solicitar cuenta docente y aprobar solicitudes (admin) |
| `/clases/:id` | Estudiante: retos, puntos y ranking. Docente: pestañas Resumen, Estudiantes, Retos, Ranking, Analítica y Configuración |
| `/clases/:id/retos/nuevo` y `…/:cid/editar` | Constructor en 5 pasos, con plantilla de ejemplo, Guardar, Probar y Publicar |
| `/clases/:id/intentos/:aid` | Terminal, explorador, objetivos, pistas, temporizador y tutor según el docente |

Todas las páginas son responsivas: en móvil las pestañas se desplazan en horizontal y la barra de acciones del constructor queda fija abajo. Las tres últimas se cargan de forma diferida.
