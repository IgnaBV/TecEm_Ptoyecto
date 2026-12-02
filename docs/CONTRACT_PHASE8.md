# Contrato de la Fase 8: dashboard, analítica y Laboratorio IA

## 1. API

| Endpoint | Sesión | Contenido |
|---|---|---|
| `GET /api/v1/progress/me/analytics` | Sí | `xp_timeline` (por día: xp, bonus_xp, acumulado), estadísticas por misión, `status_counts`, desglose de comandos y `xp_by_reason`. |
| `GET /api/v1/ai/datasets` | No | Resumen de los datasets: registros, particiones, frases por intención, distribuciones del objetivo y de la dificultad, aviso de datos sintéticos. |
| `GET /api/v1/ai/adaptive/insights` | No | Importancia por permutación (media de los folds de CV), distribución de entrenamiento por feature y compatibilidad agregada de los estudiantes reales. |
| `GET /api/v1/ai/metrics` | No | Reportes completos de entrenamiento (ya existía en la Fase 3). |

Ningún endpoint público expone datos personales: la compatibilidad solo devuelve recuentos.

## 2. Dashboard (`/progreso`)

- Indicadores con contador animado (XP, nivel, misiones, precisión).
- Gráficas SVG propias, sin dependencias: área de XP acumulada, donut de intentos por estado, columnas de comandos correctos y fallidos por misión.
- Cada gráfica tiene `aria-label` con el resumen y una tabla oculta para lectores de pantalla.
- La analítica se carga aparte: si falla, el resto del progreso sigue visible.

## 3. Laboratorio IA (`/laboratorio-ia`)

Página con carga diferida (chunk propio de ~22 kB):

1. Estado de los dos modelos (versión, algoritmo, fecha).
2. Demo del tutor: frase libre o ejemplos → intención, comando, confianza y probabilidades. Nunca ejecuta nada.
3. Simulador adaptativo: perfil con deslizadores → intentos estimados y bono de esfuerzo según la política v1.0.
4. Métricas: exactitud, F1, exactitud con abstención, matriz de confusión; RMSE/MAE/R² del GBR frente a sus baselines.
5. Datasets, importancia de las variables y compatibilidad real/sintética.

Si un bloque falla, se muestra un aviso y el resto sigue funcionando; si falla el estado, error con «Reintentar».

## 4. Pruebas

`RankingPage.test.tsx`, `LaboratorioIAPage.test.tsx`, `reportPaths.test.ts`, `MissionSummaryDialog.test.tsx` y `ui.test.tsx`, más los casos de analítica e insights del backend.
