import { Ban, CircleCheck, CirclePlay, Circle, Lock, type LucideIcon } from 'lucide-react'
import type { AttemptStatus, MissionStatus } from '../../types/missions.ts'

/** Texto e icono de cada estado de misión (nunca solo color). */
export const MISSION_STATUS_META: Record<MissionStatus, { label: string; icon: LucideIcon }> = {
  locked: { label: 'Bloqueada', icon: Lock },
  available: { label: 'Disponible', icon: Circle },
  in_progress: { label: 'En curso', icon: CirclePlay },
  completed: { label: 'Completada', icon: CircleCheck },
}

/** Texto de la acción principal según el estado de la misión. */
export const MISSION_ACTION_LABEL: Record<MissionStatus, string | null> = {
  locked: null,
  available: 'Iniciar',
  in_progress: 'Continuar',
  completed: 'Repetir',
}

export const ATTEMPT_STATUS_META: Record<AttemptStatus, { label: string; icon: LucideIcon }> = {
  active: { label: 'En curso', icon: CirclePlay },
  completed: { label: 'Completada', icon: CircleCheck },
  abandoned: { label: 'Abandonada', icon: Ban },
  expired: { label: 'Caducada', icon: Ban },
}
