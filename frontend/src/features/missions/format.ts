/** Formato de tiempos y fechas para misiones y progreso. Nunca inventa valores: sin dato, "—". */

export const NO_VALUE = '—'

/** "2 min 5 s" a partir de segundos (se redondea hacia abajo). */
export function formatDuration(totalSeconds: number | null | undefined): string {
  if (typeof totalSeconds !== 'number' || !Number.isFinite(totalSeconds)) return NO_VALUE
  const safe = Math.max(0, Math.floor(totalSeconds))
  const minutes = Math.floor(safe / 60)
  const seconds = safe % 60
  return `${minutes} min ${seconds} s`
}

/** Fecha y hora legibles en español; "—" si no hay fecha válida. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return NO_VALUE
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return NO_VALUE
  return new Intl.DateTimeFormat('es-ES', { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

/** Porcentaje (0..1 → "80 %"); "—" si el valor es null. */
export function formatRate(rate: number | null | undefined): string {
  if (typeof rate !== 'number' || !Number.isFinite(rate)) return NO_VALUE
  return `${Math.round(rate * 100)} %`
}

/** Número o "—" si es null. */
export function formatCount(value: number | null | undefined): string {
  return typeof value === 'number' && Number.isFinite(value) ? String(value) : NO_VALUE
}
