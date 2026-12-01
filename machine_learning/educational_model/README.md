# Motor educativo (educational_model)

> **Estado: No implementado — Fase posterior.** Este documento describe el diseño previsto; todavía no existe código, dataset ni modelo entrenado.

## Propósito

Interpretar instrucciones escritas por el estudiante en lenguaje natural (español) y recomendar el comando Linux más adecuado, acompañado de una explicación pedagógica. Es la base del **tutor IA** del Laboratorio.

Ejemplo: *"quiero ver los archivos ocultos de esta carpeta"* → `ls -a`.

## Entradas previstas

- Texto libre del estudiante (instrucción o pregunta).
- Opcional: contexto de la misión activa (para acotar las clases candidatas).

## Salidas previstas

- Comando recomendado (clase predicha), p. ej. `ls`, `cd`, `mkdir`, `chmod`, `grep`.
- Probabilidad/confianza de la predicción.
- Top-N alternativas con su probabilidad.
- Explicación breve asociada al comando (desde un catálogo curado, no generada).

## Algoritmo previsto

Pipeline de scikit-learn:

1. **Preprocesamiento NLP**: minúsculas, normalización de acentos, eliminación de signos y stopwords en español.
2. **Vectorización TF-IDF** (`TfidfVectorizer`, unigramas y bigramas).
3. **Clasificación** con `LogisticRegression` (multiclase).

## Datos previstos

Dataset propio de pares `(instrucción, comando)` redactado por el equipo, con varias formulaciones por comando.

## Evaluación prevista

Accuracy, precision/recall/F1 macro y matriz de confusión sobre un conjunto de prueba separado; resultados visibles en el panel "Laboratorio IA".

## Artefacto

`../trained_models/educational_model.joblib` (nombre tentativo).
