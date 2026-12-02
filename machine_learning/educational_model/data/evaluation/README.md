# Evaluación independiente del motor educativo (congelada)

Conjunto de evaluación final de la Fase 3.1 ([contrato §2.2](../../../../docs/CONTRACT_PHASE3_1.md)).

## Regla de uso

**Solo para la evaluación final** (`evaluate.py` / `compare_versions.py`).

Está **prohibido** usarlo en:
- el entrenamiento;
- la selección de hiperparámetros;
- la calibración de los umbrales de abstención;
- la corrección o limpieza del dataset.

Si una frase de entrenamiento es casi-duplicada de una de evaluación, se elimina **del entrenamiento**. Este conjunto nunca se modifica.

## Archivos

| Archivo | Contenido |
|---|---|
| `independent_eval.csv` | 300 frases del dominio, exactamente 30 por intent. Columnas: `id,text,intent,command,source,group_id`. Cada frase es independiente y tiene su propio `group_id`. |
| `ood_eval.csv` | 134 frases en las que el modelo debe abstenerse. Columnas: `id,text,expected_reason,category,source`. |
| `MANIFEST.json` | SHA-256, filas, conteos, fecha (UTC), procedencia, limitaciones, regla de uso y mapeo categoría → razón. |
| `.gitattributes` | Desactiva la conversión de fin de línea para que los hashes no cambien al hacer checkout en Windows. |

### Conteos de `ood_eval.csv` por categoría

| Categoría | Filas | `expected_reason` | Razones aceptadas como abstención correcta |
|---|---|---|---|
| `out_of_domain` | 32 | `out_of_scope` | `out_of_scope`, `low_confidence`, `ambiguous` |
| `unsupported` (otros comandos o tareas de terminal) | 24 | `out_of_scope` | `out_of_scope`, `low_confidence`, `ambiguous` |
| `negative` | 22 | `out_of_scope` | `out_of_scope` |
| `ambiguous` | 22 | `ambiguous` | `ambiguous`, `low_confidence`, `out_of_scope` |
| `multi_intent` | 22 | `ambiguous` | `ambiguous` |
| `invalid` | 12 | `invalid_input` | `invalid_input`, `empty_input` |

Las razones son las de `abstention.REASONS`. Para las métricas OOD lo principal es que el modelo se abstenga; la razón concreta es información secundaria.

## Procedencia

- Lo redactó a mano un agente de IA para el proyecto, **a ciegas** del dataset de entrenamiento v2: no leyó `data/raw`, `data/processed`, `data/v1`, `data/abstention` ni los reportes.
- Cada frase se escribió una a una, sin plantillas ni sustitución de nombres.
- Incluye:
  - imperativos, tú y usted;
  - preguntas directas e indirectas;
  - registro coloquial;
  - sinónimos;
  - en torno al 15 % de erratas;
  - casos que distinguen intents parecidos.
- **No son instrucciones de estudiantes reales.**

## Limitaciones

- **Mismo tipo de autor (IA) que el dataset de entrenamiento.** Puede compartir su sesgo de estilo, así que las métricas pueden ser optimistas frente a estudiantes reales.
- **Tamaño reducido.** Con 30 frases por intent, una frase equivale a unos 3,3 puntos de recall.
- **Erratas imaginadas.** Las erratas son típicas, pero no se observaron en usuarios reales.
- **Juicio del autor.** La categoría y la razón esperada de las frases OOD son decisión del autor, y alguna frase límite admite otra lectura.

## Verificación

```powershell
backend\.venv\Scripts\python.exe -m machine_learning.educational_model.evaluation_manifest --check
backend\.venv\Scripts\python.exe -m pytest machine_learning\tests\test_educational_evaluation_set.py -q
```

Sin `--check`, el script regenera `MANIFEST.json`. Si los CSV no cambian, conserva la fecha original.
