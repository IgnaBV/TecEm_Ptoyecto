# Informe SQA: Fases 1 a 10

Fecha: 2 de diciembre de 2026. Rama: `lucas`.

## 1. Resultado

| Suite | Antes | Después |
|---|---|---|
| Backend (pytest) | 892 ok + 1 xfail | **924 ok** + 1 xfail + 1 skip (BD local ausente) |
| Machine Learning | 214 ok + 9 skip | 214 ok + 9 skip (artefactos v1 ignorados por Git) |
| Frontend (vitest) | 432 ok | **456 ok** |
| Typecheck / lint / build | limpio | limpio (0 avisos de oxlint) |
| Smoke e2e (servidor real + modelos) | — | 22/22 verificaciones |
| `npm audit --omit=dev` | — | 0 vulnerabilidades |

El xfail es un error real y documentado del clasificador (`lo que hay aquí` → `limpiar_terminal`).

## 2. Hallazgos de las Fases 1 a 6

| # | Severidad | Hallazgo | Estado |
|---|---|---|---|
| 1 | Alta | El libro de XP **no** admitía `adaptive_bonus`, aunque el roadmap decía que estaba reservado. | Corregido (migración 0004). |
| 2 | Media | La API no enviaba cabeceras de seguridad (`nosniff`, `X-Frame-Options`, `no-store`…). | Corregido (middleware + test). |
| 3 | Media | El README y el roadmap enlazan contratos e informes que no están en el repositorio (`CONTRACT_PHASE1/3/3_1/4/5/5_1/6.md`, `informe-fase-*.md`). | Pendiente: hay que subirlos o quitar los enlaces. |
| 4 | Baja | El roadmap dice 223 pruebas de ML; en un clon limpio pasan 214 y se omiten 9 (artefactos v1 no versionados). | Documentado. |
| 5 | Baja | Textos obsoletos: Home decía «Ahora mismo, en la Fase 1…» y el sidebar «fase_1 · base del proyecto». | Corregido. |
| 6 | Baja | El favicon usaba la paleta azul/violeta anterior a la guía visual. | Corregido (logo nuevo). |
| 7 | Baja | `FeatureReport.model_version` está tipado como `string` en el frontend, pero el backend puede enviar `null`. | Pendiente menor. |
| 8 | Baja | Un downgrade de varios pasos no es atómico (0004→0003 se aplica antes de que 0003 se niegue). No pierde datos. | Documentado. |
| 9 | Info | Reentrenar produce artefactos con otro SHA pero métricas idénticas (entrenamiento reproducible). | Verificado. |

## 3. Hallazgos de la integración real/sintética (Fase 7)

- `progress_rate` usa 12 misiones frente a 40: se reescala `missions_completed`.
- Estudiantes muy rápidos quedan fuera de rango en `average_time_seconds` y `accuracy` (visto en el smoke e2e). La predicción se recorta al rango del generador y la página Laboratorio IA lo muestra.
- Estudiantes sin historial usan la prioridad del catálogo, no el modelo.

## 4. Rendimiento

- El Laboratorio IA se carga en diferido: el bundle principal bajó de 454 kB a 432 kB.
- El ranking usa tres consultas agregadas, sin N+1.
- Las animaciones respetan `prefers-reduced-motion`.

## 5. Recomendaciones

1. Subir los contratos e informes que faltan (hallazgo 3).
2. Recoger datos reales para reentrenar el modelo adaptativo y dejar de depender de datos sintéticos.
3. Añadir `pip-audit` al proceso de pruebas del backend.

## 6. Fases 8.1 a 8.3: docentes, clases y retos (3 de diciembre de 2026)

| Suite | Resultado |
|---|---|
| Backend (pytest) | **1170 ok** + 1 xfail (41 pruebas nuevas del módulo y de la migración 0007) |
| Frontend (vitest) | **531 ok** (20 nuevas) |
| Typecheck / lint / build | limpio |
| E2e con servidor real | docente + 2 estudiantes: 600 puntos (500 + 100 de autonomía), ranking, analítica y marca de apoyo correctos; un estudiante recibe 404 en la analítica |
| Revisión visual | escritorio (1366 px) y móvil (375 px) sin desbordamientos en el panel, el constructor ni la pantalla del reto |

Cobertura de las pruebas del módulo:

- Permisos y aislamiento entre clases, CSRF y CLI de roles.
- Validación de la especificación y versiones.
- Vista previa sin puntos y reto e2e de la empresa.
- Límites de intentos, fechas y tiempo.
- Puntos sin duplicar, bono de autonomía y bonificación adaptativa (con y sin modelo).
- Ranking independiente de la XP global, analítica y los tres modos del tutor.

Hallazgo corregido: en SQLite, Alembic confirmaba cada revisión por separado. Una bajada encadenada que fallaba a mitad dejaba la base en una revisión intermedia. Ahora `alembic/env.py` usa DDL transaccional y la bajada se deshace entera.

