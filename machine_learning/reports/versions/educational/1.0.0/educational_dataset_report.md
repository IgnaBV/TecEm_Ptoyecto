# Reporte del dataset educativo (commands.csv)

> Fase 2: datos listos; entrenamiento en Fase 3. Variable objetivo: `intent`. Este reporte solo contiene datos medidos sobre el dataset; no hay métricas de modelo.

## Procedencia

Todas las frases son redactadas para el proyecto RootQuest; ninguna procede de usuarios reales. Las filas con source='manual' son frases base escritas a mano en build_dataset.py. Las filas con source='synthetic_variation' son variantes generadas artificialmente (semilla 42) a partir de una frase base: sin tildes ni signos de apertura, uno o dos errores ortográficos realistas de estudiante (b/v, ll/y, c/s/z, h omitida, letra omitida o vecina del teclado) y, a veces, abreviaturas ("q", "pa") o cambio de registro ("porfa", "oye"). Cada variante comparte group_id con su frase base.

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
| chars | 41.81 | 12 | 71 |
| words | 7.02 | 2 | 13 |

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

Comparación de candidatos calculada SOLO con train: vocabulario y sparsity sobre todo train; OOV por validación cruzada por grupos dentro de train (StratifiedGroupKFold, 5 pliegues, shuffle=True, semilla 42). El vectorizador no se guarda. Sin clasificador ni métricas de clasificación.

| Config | Vocabulario (train) | No-ceros/doc | Sparsity % | OOV CV % (ocurrencias) | OOV CV % (tipos, media) | Docs validación 100 % OOV |
|---|---|---|---|---|---|---|
| word_1_2 | 951 | 12.93 | 98.6401 | 47.24 | 61.95 | 0/192 |
| char_wb_2_5 | 3264 | 119.63 | 96.3349 | 13.94 | 26.48 | 0/192 |
| word_char_union | 4215 | 132.56 | 96.855 | 17.02 | 32.14 | 0/192 |

### OOV sobre test (solo descriptivo)

DESCRIPTIVO: % de términos de test fuera del vocabulario de un vectorizador ajustado en todo train. No se usa para elegir configuración; test solo se usa en la evaluación final de la Fase 3.

| Config | OOV test % (ocurrencias) | OOV test % (tipos) | Docs test 100 % OOV |
|---|---|---|---|
| word_1_2 | 41.4 | 53.82 | 0 |
| char_wb_2_5 | 11.26 | 21.46 | 0 |
| word_char_union | 14.12 | 26.78 | 0 |
