/** Tipos del ranking, la gamificación adaptativa (Fase 7) y la analítica (Fase 8). */

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export interface RankingEntry {
  position: number
  username: string
  display_name: string
  xp_total: number
  level: number
  level_title: string
  missions_completed: number
  achievements: number
  is_me: boolean
}

export interface RankingMe extends RankingEntry {
  /** 0 = último, 1 = primero. */
  standing: number
  /** XP que faltan para adelantar al siguiente; `null` si ya eres primero. */
  xp_to_next_position: number | null
}

/** GET /ranking */
export interface RankingResponse {
  total: number
  items: RankingEntry[]
  me: RankingMe | null
  generated_at: string
}

export type AdaptiveBonusStatus = 'applied' | 'no_bonus' | 'model_unavailable' | 'prediction_failed'

/** Decisión de bonificación (también aparece en el resumen de una misión completada). */
export interface AdaptiveBonus {
  status: AdaptiveBonusStatus
  bonus_xp: number
  predicted_attempts: number | null
  /** `model`, `catalog_prior` (sin historial) o `none`. */
  source: string
  difficulty_pct: number
  catch_up_pct: number
  performance_pct: number
  total_pct: number
  ranking_position: number | null
  ranking_total: number | null
  model_version: string | null
  policy_version: string
}

export interface AdaptiveHistoryItem {
  mission_id: string
  mission_title: string
  base_xp: number
  bonus: AdaptiveBonus
  created_at: string
}

/** GET /progress/me/adaptive */
export interface AdaptiveOverview {
  model_available: boolean
  model_version: string | null
  policy_version: string
  ranking: { position: number; total: number; standing: number } | null
  next_mission: { id: string; title: string; difficulty: number; xp_reward: number } | null
  preview: AdaptiveBonus | null
  total_bonus_xp: number
  history: AdaptiveHistoryItem[]
}

export interface XpTimelinePoint {
  day: string
  xp: number
  bonus_xp: number
  cumulative: number
}

export interface MissionAnalytics {
  mission_id: string
  title: string
  chapter: number
  difficulty: number
  attempts: number
  completed: boolean
  best_seconds: number | null
  commands_total: number
  commands_failed: number
  hints_used: number
  xp_earned: number
}

/** GET /progress/me/analytics */
export interface AnalyticsResponse {
  xp_timeline: XpTimelinePoint[]
  missions: MissionAnalytics[]
  status_counts: { active: number; completed: number; abandoned: number; expired: number }
  commands: { success: number; failed: number; syntax_errors: number; invalid_operations: number }
  xp_by_reason: Record<string, number>
}

export function isRankingResponse(value: unknown): value is RankingResponse {
  return isRecord(value) && typeof value['total'] === 'number' && Array.isArray(value['items'])
}

export function isAdaptiveOverview(value: unknown): value is AdaptiveOverview {
  return isRecord(value) && typeof value['model_available'] === 'boolean' && Array.isArray(value['history'])
}

export function isAnalyticsResponse(value: unknown): value is AnalyticsResponse {
  return (
    isRecord(value) &&
    Array.isArray(value['xp_timeline']) &&
    Array.isArray(value['missions']) &&
    isRecord(value['status_counts']) &&
    isRecord(value['commands'])
  )
}
