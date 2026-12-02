# Contrato de la Fase 7: ranking y gamificación adaptativa

## 1. Alcance

- Ranking competitivo entre estudiantes activos.
- Verificación de compatibilidad entre los datos reales y los sintéticos del modelo adaptativo.
- Bonificación adaptativa de XP calculada con el Gradient Boosting Regressor y una política versionada.

## 2. Ranking

`GET /api/v1/ranking?limit=1..100 (50)&offset>=0`. Requiere sesión (401 sin ella).

- Solo cuenta usuarios `ACTIVE` con rol `STUDENT`.
- Orden: XP total desc, misiones completadas desc, momento en que se alcanzó esa XP asc, id asc.
- Posición de competición: empatan quienes tienen la misma XP y las mismas misiones.
- Nunca expone `email` ni `id`. Cada fila trae `position`, `username`, `display_name`, `xp_total`, `level`, `level_title`, `missions_completed`, `achievements`, `is_me`.
- `me` (siempre, aunque no esté en la página): fila propia + `standing` (0 = último, 1 = primero) + `xp_to_next_position` (`null` si es primero; mínimo 1).

## 3. Compatibilidad datos reales / sintéticos

El modelo se entrenó con un temario sintético de 40 misiones; RootQuest tiene 12. Antes de predecir, `services/progress/compatibility.py`:

1. Reescala `missions_completed` a `round(progress_rate × 40)`.
2. Recorta cada feature al rango del generador sintético.
3. Limita `current_streak` a `missions_completed` reescalado.
4. Registra cada transformación en `transformations`.

Además compara cada feature con la distribución de `train.csv` (p01–p99) y la etiqueta `in_distribution`, `out_of_distribution` o `unknown`. El resumen se publica en `GET /api/v1/ai/adaptive/insights`.

## 4. Política de bonificación v1.0

Fracciones de la XP base de la misión:

| Componente | Regla |
|---|---|
| Esfuerzo (difficulty) | `min(0.25, (intentos_predichos − 1) / 4 × 0.25)` |
| Remontada (catch_up) | con 3 o más estudiantes: `0.20 × max(0, 0.5 − standing) / 0.5` |
| Rendimiento (performance) | `0.05` si no se usaron pistas y la precisión es ≥ 0.8 |

- Total máximo 40 %, redondeado a múltiplos de 5 XP.
- Sin historial suficiente se usa la prioridad del catálogo (`catalog_prior`): `1 + (dificultad − 1) × 0.5`.
- Modelo no cargado → `model_unavailable`, bono 0. Excepción del modelo → `prediction_failed`, bono 0. Nunca bloquea la misión.
- La posición se toma **antes** de sumar la XP de la misión.

## 5. Persistencia (migración `0004_ranking_adaptive`)

- `xp_transactions.reason` admite `mission_completion` y `adaptive_bonus` (antes solo el primero, aunque el roadmap decía lo contrario).
- Tabla `adaptive_rewards` (una fila por intento, `uq_adaptive_rewards_attempt`) con estado, XP base y bono, predicción, posición, componentes JSON y versiones de modelo y política.
- El bono se escribe en un savepoint con `operation_key = adaptive_bonus:{user}:{mission}`: no se duplica con peticiones simultáneas.
- El downgrade a 0003 se niega si existen bonos (perdería XP).

## 6. API

- `POST /missions/attempts/{id}/validate`: `summary` añade `base_xp`, `bonus_xp` y `adaptive_bonus` (`xp_awarded = base + bono`).
- `GET /progress/me/adaptive`: disponibilidad del modelo, posición, siguiente misión, vista previa del bono (sin el componente de rendimiento) e historial.

## 7. Pruebas

`backend/tests/test_phase7_ranking_adaptive.py` (31 casos) y las pruebas de migración de 0004. Smoke e2e con servidor real: 22 verificaciones.
