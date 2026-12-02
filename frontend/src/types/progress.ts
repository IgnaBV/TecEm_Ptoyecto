/** Tipos del progreso del estudiante (contrato Fase 6 §6, §7, §8 y §10.2). */

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** Nivel calculado por el backend a partir del XP total (contrato §6). */
export interface LevelInfo {
  level: number
  title: string
  xp_total: number
  current_level_min_xp: number
  /** `null` en el nivel máximo. */
  next_level_xp: number | null
  /** Título del siguiente nivel; `null` en el nivel máximo. */
  next_level_title: string | null
  /** `null` en el nivel máximo. */
  xp_to_next: number | null
  /** 0..1; en el nivel máximo vale 1. */
  progress: number
  is_max: boolean
}

/** Indicadores básicos de rendimiento. Los `null` significan "sin datos", nunca 0. */
export interface PerformanceSummary {
  attempts_total: number
  attempts_completed: number
  attempts_abandoned: number
  attempts_expired: number
  replays: number
  commands_total: number
  commands_success: number
  command_success_rate: number | null
  syntax_errors: number
  invalid_operations: number
  help_requests: number
  hints_used: number
  average_completion_seconds: number | null
}

/** Informe de características del modelo adaptativo (solo lectura para el cliente). */
export interface FeatureReport {
  ready: boolean
  reason: string | null
  model_version: string
  features: Record<string, number | null>
  compatibility: Record<string, string>
  computed_at: string
  history_window_end: string | null
}

/** GET /progress/me */
export interface ProgressOverview {
  xp_total: number
  level: LevelInfo
  missions_completed: number
  missions_total: number
  missions_pending: number
  achievements_earned: number
  achievements_total: number
  active_attempt_id: string | null
  performance: PerformanceSummary
}

/**
 * Un intento del historial (GET /progress/me/history). El contrato solo fija
 * las métricas de §8.1; los campos de identidad se añaden aquí.
 */
export interface AttemptHistoryItem {
  attempt_id: string
  mission_id: string
  mission_title: string
  status: 'active' | 'completed' | 'abandoned' | 'expired'
  attempt_number: number
  is_replay: boolean
  started_at: string
  ended_at: string | null
  elapsed_seconds: number
  commands_total: number
  commands_success: number
  commands_failed: number
  syntax_errors: number
  invalid_operations: number
  restarts: number
  validation_requests: number
  objectives_completed: number
  objectives_total: number
  help_requests: number
  hints_used: number
}

export interface AttemptHistoryPage {
  total: number
  items: AttemptHistoryItem[]
}

export interface AchievementItem {
  id: string
  title: string
  description: string
  earned: boolean
  earned_at: string | null
}

export interface AchievementsResponse {
  items: AchievementItem[]
}

export interface XpItem {
  amount: number
  reason: string
  mission_id: string
  mission_title: string
  attempt_id: string | null
  created_at: string
}

export interface XpPage {
  xp_total: number
  total: number
  items: XpItem[]
}

/** GET /progress/me/performance */
export interface PerformanceResponse {
  summary: PerformanceSummary
  adaptive_features: FeatureReport
}

export function isProgressOverview(value: unknown): value is ProgressOverview {
  return (
    isRecord(value) &&
    typeof value['xp_total'] === 'number' &&
    isRecord(value['level']) &&
    typeof value['missions_completed'] === 'number' &&
    isRecord(value['performance'])
  )
}

export function isAttemptHistoryPage(value: unknown): value is AttemptHistoryPage {
  return isRecord(value) && typeof value['total'] === 'number' && Array.isArray(value['items'])
}

export function isAchievementsResponse(value: unknown): value is AchievementsResponse {
  return isRecord(value) && Array.isArray(value['items'])
}

export function isXpPage(value: unknown): value is XpPage {
  return isRecord(value) && typeof value['xp_total'] === 'number' && Array.isArray(value['items'])
}

export function isPerformanceResponse(value: unknown): value is PerformanceResponse {
  return isRecord(value) && isRecord(value['summary']) && isRecord(value['adaptive_features'])
}
