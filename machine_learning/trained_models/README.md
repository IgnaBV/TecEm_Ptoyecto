# trained_models/

Esta carpeta guarda los artefactos de los modelos entrenados en la Fase 3. **Están ignorados por Git**: se regeneran con los scripts de entrenamiento.

| Archivo | Contenido |
|---|---|
| `educational_pipeline.joblib` | Pipeline completo de scikit-learn: normalización + TF-IDF ajustado + LogisticRegression. |
| `educational_metadata.json` | Metadatos del modelo educativo: versión, hiperparámetros, clases, umbrales de abstención, métricas, hashes de datasets, dependencias, limitaciones y SHA-256 del artefacto. |
| `adaptive_model.joblib` | Regresor del motor adaptativo. |
| `adaptive_metadata.json` | Metadatos del modelo adaptativo: features usadas y excluidas, recorte a [1, 10], métricas, procedencia sintética y SHA-256. |

## Regenerar

```powershell
.\scripts\train-models.ps1
```

## Seguridad

joblib usa pickle, así que deserializar un archivo puede ejecutar código. Por eso `machine_learning/common/artifacts.py::load_artifact`:
- solo carga archivos de esta carpeta, configurada en el backend con `ML_MODELS_DIR`;
- verifica antes que el SHA-256 coincida con el registrado en los metadatos.

**No copies aquí artefactos de origen desconocido.**
