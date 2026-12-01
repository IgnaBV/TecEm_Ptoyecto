# Contrato compartido: Fase 3 (modelos ↔ backend)

Este documento es la fuente única de verdad para los agentes que entrenan los modelos y para el agente que los integra en el backend. Ningún agente lo modifica; los cambios los decide el coordinador.

## 1. Convenciones generales
- **Entorno:** un único venv, `backend\.venv`. Los módulos de ML se ejecutan desde la raíz con `python -m machine_learning.<...>`.
- **Utilidades comunes (ya existen):**
  - `machine_learning/common/paths.py`: rutas de artefactos y reportes.
  - `machine_learning/common/artifacts.py`: `save_artifact`, `load_artifact` (verifica SHA-256), `dataset_fingerprint`, `dependency_versions`, `utc_now_iso` y `ArtifactError`, cuyos códigos son cortos y no contienen rutas.
  - `machine_learning/common/splitting.py` y `reporting.py`.
- **Semilla:** `SEED = 42` en todos los componentes aleatorios.
- **Datos:** los conjuntos de test (`data/processed/test.csv`) solo se usan en la evaluación final. La selección de hiperparámetros y de umbrales se hace únicamente con train y validación cruzada por grupos.
- **joblib:** solo se cargan artefactos locales de `machine_learning/trained_models/`, con verificación de hash.

## 2. Artefactos

| Archivo (`machine_learning/trained_models/`) | Contenido |
|---|---|
| `educational_pipeline.joblib` | `sklearn.pipeline.Pipeline` ya ajustado: normalización + TF-IDF + LogisticRegression. |
| `educational_metadata.json` | Metadatos del modelo educativo (§4). |
| `adaptive_model.joblib` | Estimador ya ajustado (Pipeline o regresor). |
| `adaptive_metadata.json` | Metadatos del modelo adaptativo (§4). |

Ambos se generan con `save_artifact` y se ignoran en Git; se reproducen con los scripts de entrenamiento.

## 3. Interfaces de inferencia (Python)

El backend **solo** usa estas clases. Nunca carga el joblib por su cuenta ni reentrena.

### `machine_learning/educational_model/inference.py`
```python
class EducationalPredictor:
    @classmethod
    def from_files(cls, model_path: Path = EDUCATIONAL_MODEL_FILE,
                   metadata_path: Path = EDUCATIONAL_METADATA_FILE) -> "EducationalPredictor": ...
    metadata: dict
    version: str
    def predict(self, text: str) -> dict: ...
```

Forma exacta del `dict` que devuelve `predict`:
```json
{
  "text": "Quiero crear una carpeta",
  "accepted": true,
  "abstention_reason": null,
  "intent": "crear_directorio",
  "command": "mkdir",
  "confidence": 0.87,
  "explanation": "...", "syntax": "mkdir nombre_directorio", "example": "mkdir proyectos",
  "message": "texto corto en español para el estudiante",
  "candidates": [{"intent": "crear_directorio", "command": "mkdir", "probability": 0.87}, ...]
}
```
- **`accepted`:** booleano. Indica si la predicción se acepta o el servicio se abstiene.
- **`abstention_reason`:** `null` o uno de `"empty_input"`, `"invalid_input"`, `"out_of_scope"`, `"low_confidence"` o `"ambiguous"`.
- **`candidates`:** las 3 intenciones más probables, siempre ordenadas de mayor a menor probabilidad. Son informativas: con `accepted=false` no constituyen una recomendación.
- **Si `accepted=false`:** `intent`, `command`, `explanation`, `syntax` y `example` valen `null`. `confidence` es la probabilidad máxima real, o `null` si la entrada es vacía o inválida. `message` explica la abstención.
- **`text`:** se conserva el texto original, sin normalizar.
- **Sin ejecución:** nunca se ejecuta ningún comando.

### `machine_learning/adaptive_model/inference.py`
```python
class AdaptivePredictor:
    @classmethod
    def from_files(cls, model_path: Path = ADAPTIVE_MODEL_FILE,
                   metadata_path: Path = ADAPTIVE_METADATA_FILE) -> "AdaptivePredictor": ...
    metadata: dict
    version: str
    feature_names: list[str]  # features que usa el modelo, en orden (de metadata["features"])
    def predict(self, features: Mapping[str, float]) -> dict: ...
```

`predict` lanza `ValueError` si falta una feature requerida o si algún valor no es finito. Las claves extra que el modelo no usa se ignoran y se informan. Forma exacta del `dict` que devuelve:
```json
{
  "predicted_attempts": 3.8,
  "raw_prediction": 3.83,
  "clipped": false,
  "model": "gradient_boosting_regressor",
  "model_version": "1.0.0",
  "features_used": ["..."],
  "ignored_features": ["ranking_percentile"],
  "trained_on_synthetic_data": true
}
```
- **`predicted_attempts`:** la predicción recortada a [1, 10], sin redondear.
- **`raw_prediction`:** la salida del modelo sin recortar.
- **`clipped`:** `true` si se aplicó el recorte.
- **`model`:** el `algorithm_id` de los metadatos.

## 4. Metadatos (claves mínimas)

**Ambos modelos:**

| Clave | Contenido |
|---|---|
| `name` | Nombre del modelo |
| `version` | Versión del modelo |
| `algorithm` | Algoritmo, en texto legible |
| `algorithm_id` | Identificador del algoritmo |
| `hyperparameters` | Hiperparámetros seleccionados |
| `features` | Features que espera el modelo |
| `target` | Variable objetivo |
| `trained_at` | Fecha y hora, generada con `utc_now_iso` |
| `seed` | Semilla aleatoria |
| `dependencies` | Versiones de las dependencias |
| `datasets` | Hashes de los datasets usados (`dataset_fingerprint`) |
| `metrics` | Métricas principales, de CV y de test |
| `data_provenance` | Procedencia de los datos |
| `limitations` | Lista de limitaciones conocidas |
| `artifact` | Archivo y SHA-256. Lo añade `save_artifact` |

**Solo el modelo educativo:**
- `classes`: las 10 intenciones.
- `commands`: correspondencia intent → comando.
- `abstention`: umbrales y reglas, con la evidencia de cómo se eligieron.

**Solo el modelo adaptativo:**
- `all_input_features`: las 8 features.
- `excluded_features`: las features descartadas y el motivo.
- `target_range`: `[1, 10]`.
- `target_censoring`: un 10 significa "10 o más".
- `prediction_clipping`: `{"min": 1, "max": 10}`.
- `ranking_percentile_decision`: la decisión sobre usar o no `ranking_percentile`.
- `trained_on_synthetic_data`: `true`.

## 5. Reportes de entrenamiento

- **Archivos:** `machine_learning/reports/educational_training_report.{json,md}` y `adaptive_training_report.{json,md}`.
- **Clave obligatoria del JSON:** `"summary"`, que reúne los indicadores clave: modelo elegido, métrica principal en CV (media ± desviación), métricas de test y baseline.
- **Resto del JSON:** el detalle completo (todas las configuraciones evaluadas, métricas por fold, matrices, segmentos, etc.).
- **Valores:** solo datos medidos.
- **Uso:** el endpoint `/api/v1/ai/metrics` sirve estos JSON tal cual.

## 6. API del backend (prefijo `/api/v1/ai`)

| Método y ruta | Respuesta |
|---|---|
| `GET /status` | `{"models": {"educational": S, "adaptive": S}}` |
| `POST /educational/predict` | Cuerpo `{"text": str}` (máx. 500 caracteres; `""` está permitido y devuelve una abstención `empty_input` con 200). Devuelve el dict de `EducationalPredictor.predict`. 503 si el modelo no está disponible. |
| `POST /adaptive/predict` | Cuerpo con las 8 features del §7. Devuelve el dict de `AdaptivePredictor.predict`. 503 si el modelo no está disponible y 422 si la validación falla. |
| `GET /metrics` | `{"educational": {"available": bool, "report": obj\|null}, "adaptive": {...}}` |

Donde `S = {"available": bool, "status": "loaded"|"not_found"|"error", "version": str|null, "algorithm": str|null, "trained_at": str|null, "error": str|null}`, y `error` es un código corto sin rutas ni trazas.

- **Carga de modelos:** se hace una sola vez, en el `lifespan` del backend. Si falla, se registra el estado y la app sigue funcionando: `/api/v1/health` se mantiene operativo sin modelos.
- **Sin entrenamiento en la API:** no se entrena nada ni en el arranque ni en las peticiones.
- **Rutas:** las rutas de artefactos y reportes se configuran en `backend/app/core/config.py`, con valores por defecto relativos al repositorio (`../machine_learning/trained_models` y `../machine_learning/reports`, relativos a `backend/`).

## 7. Entrada del endpoint adaptativo (rangos de `adaptive_model/preprocessing.py`)

| Campo | Tipo y rango |
|---|---|
| `ranking_percentile` | float [0, 1]. **Opcional:** si el modelo seleccionado no lo usa, se acepta y se ignora (aparece en `ignored_features`); si el modelo lo usa y falta, 422. |
| `missions_completed` | int ≥ 0 |
| `accuracy` | float [0, 1] |
| `average_attempts` | float [1, 10] |
| `average_time_seconds` | float, rango del esquema |
| `current_streak` | int ≥ 0 y ≤ `missions_completed` |
| `difficulty` | int [1, 5] |
| `progress_rate` | float [0, 1] |

Los valores no finitos (NaN, Infinity) se rechazan con 422.
