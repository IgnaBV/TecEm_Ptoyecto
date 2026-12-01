# machine_learning/

> **Estado: No implementado — Fase posterior.** En la Fase 1 esta carpeta solo contiene documentación y la estructura prevista. No hay código de entrenamiento, datasets ni dependencias de IA instaladas.

Esta carpeta agrupará todo lo relacionado con los modelos de inteligencia artificial de RootQuest. Los modelos se entrenan **localmente** con scikit-learn; RootQuest no utiliza servicios externos de IA.

## Estructura

| Carpeta | Propósito |
|---|---|
| [`educational_model/`](educational_model/README.md) | Motor educativo: interpreta instrucciones en lenguaje natural y recomienda comandos Linux (NLP + TF-IDF + Logistic Regression). |
| [`adaptive_model/`](adaptive_model/README.md) | Motor adaptativo: personaliza recompensas (XP/puntos) según el desempeño del estudiante (Gradient Boosting Regressor). |
| [`trained_models/`](trained_models/README.md) | Artefactos serializados (`.joblib`) que el backend cargará en tiempo de ejecución. Ignorados por Git. |

## Stack previsto (fases posteriores)

- `scikit-learn` — modelos y pipelines.
- `pandas`, `numpy` — preparación de datos.
- `joblib` — serialización de modelos entrenados.

## Integración prevista con el backend

1. Un script de entrenamiento (fase posterior) genera un artefacto en `trained_models/`.
2. El backend (servicio dedicado en `backend/app/services/`) carga el artefacto al iniciar.
3. Los endpoints de la API exponen predicciones; el frontend nunca accede a los modelos directamente.
4. Las métricas de evaluación se mostrarán en el panel "Laboratorio IA" (`/laboratorio-ia`).
