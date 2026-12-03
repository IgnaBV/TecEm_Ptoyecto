/** Tipos del catálogo, de los intentos y de la validación de misiones (contrato Fase 6 §10.1). */
import type { LabExecuteResponse } from './lab.ts'
import type { LevelInfo } from './progress.ts'
import type { AdaptiveBonus } from './ranking.ts'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** Estado de una misión para el estudiante; `null` para invitados. */
export type MissionStatus = 'locked' | 'available' | 'in_progress' | 'completed'

export type AttemptStatus = 'active' | 'completed' | 'abandoned' | 'expired'

export interface MissionPrerequisite {
  id: string
  title: string
  /** `null` para invitados. */
  completed: boolean | null
}

export interface MissionSummary {
  id: string
  chapter: number
  position: number
  title: string
  summary: string
  difficulty: number
  /** 'Básica' | 'Intermedia' | 'Avanzada' (lo calcula el backend). */
  difficulty_label: string
  xp_reward: number
  commands: string[]
  status: MissionStatus | null
  prerequisites: MissionPrerequisite[]
  objectives_total: number
}

export interface MissionObjectiveSpec {
  key: string
  description: string
}

/** GET /missions/{id}: nunca incluye condiciones, contenido de archivos ni pistas no reveladas. */
export interface MissionDetail extends MissionSummary {
  description: string
  learning_goals: string[]
  objectives: MissionObjectiveSpec[]
  hints_total: number
}

export interface MissionChapter {
  chapter: number
  title: string
  missions: MissionSummary[]
}

export interface MissionCatalogProgress {
  completed: number
  total: number
}

export interface MissionCatalogResponse {
  chapters: MissionChapter[]
  authenticated: boolean
  progress: MissionCatalogProgress | null
}

export interface ObjectiveState {
  key: string
  description: string
  completed: boolean
}

export interface HintRevealed {
  level: number
  text: string
}

export interface AttemptStats {
  commands_total: number
  commands_success: number
  commands_failed: number
  syntax_errors: number
  invalid_operations: number
  restarts: number
  validation_requests: number
  help_requests: number
  hints_used: number
}

/** Estados de la bonificación por autonomía (contrato Fase 6.1 §3.4). El backend decide el orden. */
export const AUTONOMY_STATES = [
  'available',
  'in_progress',
  'too_many_errors',
  'assisted',
  'unavailable',
  'earned',
  'not_earned',
  'replay',
] as const
export type AutonomyState = (typeof AUTONOMY_STATES)[number]

/** Bonificación por autonomía (+5 %) de un intento: `AutonomyOut` del backend (contrato Fase 6.1 §3.4). */
export interface AttemptAutonomy {
  state: AutonomyState
  /** `true` mientras no se haya usado ayuda sobre la misión (pistas o tutor). */
  eligible: boolean
  assisted: boolean
  /** Errores de la misión (`mission_errors`). */
  errors: number
  error_budget: number
  /** Órdenes evaluadas de la misión (`mission_commands`). Descriptivo. */
  commands_evaluated: number
  bonus_pct: number
  /** `true` si el predictor adaptativo está cargado. */
  policy_active: boolean
}

/** Nivel de una pista del catálogo: 1 orientación, 2 comando, 3 sintaxis (contrato Fase 6.1 §2). */
export const HINT_LEVEL_LABELS: Readonly<Record<number, string>> = {
  1: 'Orientación',
  2: 'Comando',
  3: 'Sintaxis',
}

/** Intento de misión tal como lo devuelve el backend. */
export interface AttemptView {
  attempt_id: string
  mission: MissionSummary
  status: AttemptStatus
  attempt_number: number
  is_replay: boolean
  /** `null` si el entorno ya está archivado. */
  environment_id: string | null
  started_at: string
  ended_at: string | null
  elapsed_seconds: number
  objectives: ObjectiveState[]
  objectives_completed: number
  objectives_total: number
  hints_revealed: HintRevealed[]
  hints_total: number
  stats: AttemptStats
  autonomy: AttemptAutonomy
}

/** GET /missions/active */
export interface ActiveAttemptResponse {
  attempt: AttemptView | null
}

/** POST /missions/attempts/{id}/execute */
export interface MissionExecuteResponse {
  execution: LabExecuteResponse
  objectives: ObjectiveState[]
  objectives_completed: number
  objectives_total: number
  all_objectives_met: boolean
}

export interface NextMission {
  id: string
  title: string
  status: MissionStatus
}

export interface AchievementUnlocked {
  id: string
  title: string
  description: string
}

/** Resumen de finalización: solo viene cuando `completed` es true. */
export interface CompletionSummary {
  /** XP de esta validación: base + bonificación adaptativa. */
  xp_awarded: number
  reward_status: 'granted' | 'already_rewarded'
  /** Fase 7: XP base de la misión y bonificación por separado (opcionales en respuestas antiguas). */
  base_xp?: number
  bonus_xp?: number
  adaptive_bonus?: AdaptiveBonus | null
  xp_total: number
  level: LevelInfo
  level_up: boolean
  previous_level: number
  achievements_unlocked: AchievementUnlocked[]
  elapsed_seconds: number
  stats: AttemptStats
  next_mission: NextMission | null
}

/** POST /missions/attempts/{id}/validate */
export interface ValidationResponse {
  completed: boolean
  already_completed: boolean
  objectives: ObjectiveState[]
  objectives_completed: number
  objectives_total: number
  summary: CompletionSummary | null
}

/** POST /missions/attempts/{id}/hint */
export interface HintResponse {
  hints_revealed: HintRevealed[]
  hints_total: number
}

/** Campos extra del `detail` de un 409 `active_attempt_exists` en start. */
export interface ActiveAttemptConflict {
  active_attempt_id: string
  mission_id: string
}

export function isMissionCatalogResponse(value: unknown): value is MissionCatalogResponse {
  return isRecord(value) && Array.isArray(value['chapters']) && typeof value['authenticated'] === 'boolean'
}

export function isMissionDetail(value: unknown): value is MissionDetail {
  return isRecord(value) && typeof value['id'] === 'string' && Array.isArray(value['objectives'])
}

export function isAttemptView(value: unknown): value is AttemptView {
  return (
    isRecord(value) &&
    typeof value['attempt_id'] === 'string' &&
    typeof value['status'] === 'string' &&
    isRecord(value['mission']) &&
    Array.isArray(value['objectives'])
  )
}

export function isActiveAttemptResponse(value: unknown): value is ActiveAttemptResponse {
  return isRecord(value) && 'attempt' in value && (value['attempt'] === null || isAttemptView(value['attempt']))
}

export function isMissionExecuteResponse(value: unknown): value is MissionExecuteResponse {
  return isRecord(value) && isRecord(value['execution']) && Array.isArray(value['objectives'])
}

export function isValidationResponse(value: unknown): value is ValidationResponse {
  return isRecord(value) && typeof value['completed'] === 'boolean' && Array.isArray(value['objectives'])
}

export function isHintResponse(value: unknown): value is HintResponse {
  return isRecord(value) && Array.isArray(value['hints_revealed'])
}
