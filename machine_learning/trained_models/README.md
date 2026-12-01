# trained_models/

> **Estado: No implementado — Fase posterior.** Por ahora la carpeta está vacía (solo `.gitkeep` y este README).

## Propósito

Almacenar los modelos entrenados y serializados con `joblib` que el backend cargará en tiempo de ejecución, por ejemplo:

- `educational_model.joblib` — pipeline TF-IDF + Logistic Regression.
- `adaptive_model.joblib` — Gradient Boosting Regressor.

## Política de versionado

Los artefactos **no se versionan en Git** (ver `.gitignore` raíz: `machine_learning/trained_models/*`, excepto `.gitkeep` y este README). Cada entorno los regenera ejecutando los scripts de entrenamiento que se añadirán en fases posteriores.

## Seguridad

Cargar un archivo `.joblib`/`.pkl` ejecuta código arbitrario al deserializarlo: solo deben cargarse artefactos generados localmente por el propio proyecto, nunca descargados de fuentes no confiables.
