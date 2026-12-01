# Reporte del dataset educativo (commands.csv)

> Fase 2: datos listos; entrenamiento en Fase 3. Variable objetivo: `intent`. Este reporte solo contiene datos medidos sobre el dataset; no hay métricas de modelo.

## Procedencia

Todas las frases son redactadas para el proyecto RootQuest; ninguna procede de usuarios reales. Las filas con source='manual' son frases base escritas a mano en build_dataset.py. Las filas con source='synthetic_variation' son variantes generadas artificialmente (semilla 42) a partir de una frase base: sin tildes ni signos de apertura, errores ortográficos moderados y, a veces, cambio de registro ("porfa", "oye"). Cada variante comparte group_id con su frase base.

## Registros

| Raw | Tras deduplicar | Duplicados eliminados | Train | Test | % test |
|---|---|---|---|---|---|
| 240 | 240 | 0 | 192 | 48 | 20.0 % |

## Distribución por intent

| Intent | Comando | Total | Train | Test | Grupos (train/test) |
|---|---|---|---|---|---|
| cambiar_directorio | `cd` | 24 | 18 | 6 | 12 (9/3) |
| consultar_ubicacion | `pwd` | 24 | 20 | 4 | 12 (10/2) |
| copiar_archivo | `cp` | 24 | 18 | 6 | 12 (9/3) |
| crear_archivo | `touch` | 24 | 20 | 4 | 12 (10/2) |
| crear_directorio | `mkdir` | 24 | 20 | 4 | 12 (10/2) |
| eliminar_archivo | `rm` | 24 | 20 | 4 | 12 (10/2) |
| leer_archivo | `cat` | 24 | 18 | 6 | 12 (9/3) |
| limpiar_terminal | `clear` | 24 | 20 | 4 | 12 (10/2) |
| listar_archivos | `ls` | 24 | 18 | 6 | 12 (9/3) |
| mover_archivo | `mv` | 24 | 20 | 4 | 12 (10/2) |

## Distribución por source

| Source | Total | Train | Test |
|---|---|---|---|
| manual | 120 | 96 | 24 |
| synthetic_variation | 120 | 96 | 24 |

## Valores ausentes y duplicados (raw)

| Columna | Ausentes |
|---|---|
| id | 0 |
| text | 0 |
| intent | 0 |
| command | 0 |
| source | 0 |
| group_id | 0 |

- Duplicados exactos de `text`: 0
- Duplicados tras normalizar: 0

## Longitud del texto (tras deduplicar)

| Medida | Media | Mín | Máx |
|---|---|---|---|
| chars | 41.65 | 11 | 71 |
| words | 7.02 | 2 | 12 |

## Grupos y contaminación

- `group_id` distintos: 120 (train 96, test 24)
- Grupos compartidos entre train y test: **0**
- Verificación sin contaminación: OK
- Método: common.splitting.stratified_group_split (StratifiedGroupKFold), test_size=0.2, semilla=42

## Validación

- Válido: sí
- Errores: ninguno
- Advertencias: ninguna

## Normalización

- function: preprocessing.normalize_text
- unicode: NFKC
- lowercase: True
- fold_accents: True
- keep_enye: True
- stopwords_removed: False
- decorative_punctuation_removed: ¿?¡!,;: comillas paréntesis corchetes llaves …
- kept_in_tokens: . / ~ - _

## Candidatos TF-IDF (preparación Fase 3)

Estadísticas del vectorizador ajustado solo sobre train (no se guarda). Sin clasificador ni métricas de clasificación.

| Config | Vocabulario | No-ceros/doc | Sparsity % | OOV test % (ocurrencias) | OOV test % (tipos) | Docs test 100 % OOV |
|---|---|---|---|---|---|---|
| word_1_2 | 927 | 12.84 | 98.6145 | 42.11 | 54.19 | 0 |
| char_wb_2_5 | 3196 | 118.4 | 96.2953 | 11.58 | 22.16 | 0 |
| word_char_union | 4123 | 131.24 | 96.8168 | 14.51 | 27.4 | 0 |
