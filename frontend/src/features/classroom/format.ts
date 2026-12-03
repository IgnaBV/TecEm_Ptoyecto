import type { Availability, ConditionKind, MyChallengeState, TutorMode } from '../../types/classroom.ts'

export const DIFFICULTY_LABELS: Record<number, string> = {
  1: 'Muy fácil',
  2: 'Fácil',
  3: 'Media',
  4: 'Difícil',
  5: 'Experto',
}

export const AVAILABILITY_LABELS: Record<Availability, { label: string; tone: 'success' | 'warning' | 'neutral' }> = {
  open: { label: 'Abierto', tone: 'success' },
  upcoming: { label: 'Próximamente', tone: 'warning' },
  closed: { label: 'Cerrado', tone: 'neutral' },
}

export const STATE_LABELS: Record<MyChallengeState, { label: string; tone: 'accent' | 'success' | 'danger' | 'neutral' }> = {
  not_started: { label: 'Sin empezar', tone: 'neutral' },
  active: { label: 'En curso', tone: 'accent' },
  completed: { label: 'Completado', tone: 'success' },
  failed: { label: 'Sin intentos', tone: 'danger' },
}

export const STATUS_LABELS: Record<string, { label: string; tone: 'accent' | 'success' | 'neutral' | 'warning' }> = {
  draft: { label: 'Borrador', tone: 'warning' },
  published: { label: 'Publicado', tone: 'success' },
  archived: { label: 'Archivado', tone: 'neutral' },
}

export const TUTOR_LABELS: Record<TutorMode, { label: string; help: string }> = {
  full: { label: 'Completo', help: 'El tutor puede mostrar órdenes concretas.' },
  conceptual: { label: 'Conceptual', help: 'Explica conceptos y guía sin dar la solución.' },
  off: { label: 'Desactivado', help: 'Evaluación sin tutor.' },
}

export const CONDITION_LABELS: Record<ConditionKind, string> = {
  path_exists: 'Existe la ruta',
  path_absent: 'No existe la ruta',
  file_content_equals: 'El archivo contiene exactamente',
  cwd_is: 'El directorio actual es',
  command_succeeded: 'Se ejecutó con éxito el comando',
  visited: 'Se visitó el directorio',
}

export function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('es', { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatPercent(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)} %`
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) return '—'
  const minutes = Math.round(seconds / 60)
  if (minutes < 1) return `${Math.round(seconds)} s`
  if (minutes < 60) return `${minutes} min`
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}

/** `datetime-local` (hora local) ↔ ISO en UTC. */
export function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}
