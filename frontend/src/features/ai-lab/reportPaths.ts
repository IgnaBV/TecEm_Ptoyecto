/** Lectura defensiva de los reportes JSON de entrenamiento (estructura de machine_learning/reports). */

export function pick(source: unknown, path: string): unknown {
  let current: unknown = source
  for (const key of path.split('.')) {
    if (typeof current !== 'object' || current === null) return undefined
    current = (current as Record<string, unknown>)[key]
  }
  return current
}

export function num(source: unknown, path: string): number | null {
  const value = pick(source, path)
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

export interface ConfusionMatrix {
  labels: string[]
  matrix: number[][]
}

export function confusion(source: unknown, path: string): ConfusionMatrix | null {
  const value = pick(source, path)
  const labels = pick(value, 'labels')
  const matrix = pick(value, 'matrix')
  if (!Array.isArray(labels) || !Array.isArray(matrix)) return null
  if (!labels.every((label) => typeof label === 'string')) return null
  if (!matrix.every((row) => Array.isArray(row) && row.every((cell) => typeof cell === 'number'))) return null
  return { labels: labels as string[], matrix: matrix as number[][] }
}

/** Métricas de un modelo de regresión (CV) para comparar con sus baselines. */
export interface RegressionRow {
  name: string
  rmse: number | null
  mae: number | null
  r2: number | null
}

export function adaptiveComparison(report: unknown): RegressionRow[] {
  const rows: RegressionRow[] = [
    {
      name: 'Gradient Boosting (elegido)',
      rmse: num(report, 'summary.cv.rmse.mean'),
      mae: num(report, 'summary.cv.mae.mean'),
      r2: num(report, 'summary.cv.r2.mean'),
    },
  ]
  const baselines = pick(report, 'cv.baselines')
  const names: Record<string, string> = {
    linear_regression: 'Regresión lineal',
    dummy_mean: 'Media (baseline)',
    dummy_median: 'Mediana (baseline)',
  }
  if (typeof baselines === 'object' && baselines !== null) {
    for (const key of Object.keys(baselines)) {
      rows.push({
        name: names[key] ?? key,
        rmse: num(baselines, `${key}.cv.mean.rmse`),
        mae: num(baselines, `${key}.cv.mean.mae`),
        r2: num(baselines, `${key}.cv.mean.r2`),
      })
    }
  }
  return rows
}

/** Etiquetas legibles de las intenciones y de las features. */
export const INTENT_LABELS: Record<string, string> = {
  cambiar_directorio: 'cd · cambiar directorio',
  consultar_ubicacion: 'pwd · ubicación',
  copiar_archivo: 'cp · copiar',
  crear_archivo: 'touch · crear archivo',
  crear_directorio: 'mkdir · crear carpeta',
  eliminar_archivo: 'rm · eliminar',
  leer_archivo: 'cat · leer',
  limpiar_terminal: 'clear · limpiar',
  listar_archivos: 'ls · listar',
  mover_archivo: 'mv · mover',
}

export const FEATURE_LABELS: Record<string, string> = {
  missions_completed: 'Misiones completadas',
  accuracy: 'Precisión',
  average_attempts: 'Intentos medios',
  average_time_seconds: 'Tiempo medio (s)',
  current_streak: 'Racha actual',
  difficulty: 'Dificultad',
  progress_rate: 'Avance del temario',
}

/** Frases de ejemplo de la demo educativa (la última está fuera de alcance a propósito). */
export const EXAMPLE_PHRASES = [
  'quiero crear una carpeta llamada fotos',
  'muéstrame lo que hay en este directorio',
  'borra el archivo notas.txt',
  '¿cómo hago una pizza?',
] as const

/** Mismo cálculo que la política v1.0 del backend (componente de esfuerzo), solo ilustrativo. */
export function difficultyBonusPct(predicted: number): number {
  return Math.min(0.25, (Math.max(0, predicted - 1) / 4) * 0.25)
}
