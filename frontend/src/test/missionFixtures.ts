import type {
  AttemptView,
  CompletionSummary,
  MissionCatalogResponse,
  MissionDetail,
  MissionSummary,
  ValidationResponse,
  HintResponse,
} from '../types/missions.ts'
import type {
  AchievementItem,
  AttemptHistoryItem,
  LevelInfo,
  PerformanceSummary,
  ProgressOverview,
} from '../types/progress.ts'
import { executeResponse } from './labFixtures.ts'
import type { LabExecuteResponse } from '../types/lab.ts'

export const MISSION_NOW = '2026-12-01T12:00:00Z'

export function missionSummary(overrides: Partial<MissionSummary> = {}): MissionSummary {
  return {
    id: 'm01-primera-terminal',
    chapter: 1,
    position: 1,
    title: 'Primera terminal',
    summary: 'Ejecuta tus primeros comandos.',
    difficulty: 1,
    difficulty_label: 'Básica',
    xp_reward: 100,
    commands: ['pwd', 'help'],
    status: 'available',
    prerequisites: [],
    objectives_total: 2,
    ...overrides,
  }
}

export function catalog(overrides: Partial<MissionCatalogResponse> = {}): MissionCatalogResponse {
  return {
    authenticated: true,
    progress: { completed: 0, total: 12 },
    chapters: [
      {
        chapter: 1,
        title: 'Primeros pasos',
        missions: [
          missionSummary(),
          missionSummary({
            id: 'm02-explorador',
            position: 2,
            title: 'Explorador',
            status: 'locked',
            prerequisites: [{ id: 'm01-primera-terminal', title: 'Primera terminal', completed: false }],
          }),
        ],
      },
    ],
    ...overrides,
  }
}

export function missionDetail(overrides: Partial<MissionDetail> = {}): MissionDetail {
  return {
    ...missionSummary(),
    description: 'Descripción de la misión.',
    learning_goals: ['Entender el prompt'],
    objectives: [
      { key: 'pwd', description: 'Ejecuta pwd con éxito' },
      { key: 'help', description: 'Ejecuta help con éxito' },
    ],
    hints_total: 3,
    ...overrides,
  }
}

export function objectives(completed: boolean[] = [false, false]) {
  const specs = [
    { key: 'pwd', description: 'Ejecuta pwd con éxito' },
    { key: 'help', description: 'Ejecuta help con éxito' },
  ]
  return specs.map((spec, index) => ({ ...spec, completed: completed[index] ?? false }))
}

export const ZERO_STATS = {
  commands_total: 0,
  commands_success: 0,
  commands_failed: 0,
  syntax_errors: 0,
  invalid_operations: 0,
  restarts: 0,
  validation_requests: 0,
  help_requests: 0,
  hints_used: 0,
}

export const ZERO_AUTONOMY: AttemptView['autonomy'] = {
  state: 'available',
  eligible: true,
  assisted: false,
  errors: 0,
  error_budget: 2,
  commands_evaluated: 0,
  bonus_pct: 0.05,
  policy_active: true,
}

/** Autonomía con un estado concreto (los campos se derivan del estado de forma coherente). */
export function autonomy(overrides: Partial<AttemptView['autonomy']> = {}): AttemptView['autonomy'] {
  return { ...ZERO_AUTONOMY, ...overrides }
}

export function attemptView(overrides: Partial<AttemptView> = {}): AttemptView {
  const objs = overrides.objectives ?? objectives()
  return {
    attempt_id: 'att-1',
    mission: missionSummary({ status: 'in_progress' }),
    status: 'active',
    attempt_number: 1,
    is_replay: false,
    environment_id: 'env-1',
    started_at: MISSION_NOW,
    ended_at: null,
    elapsed_seconds: 0,
    objectives: objs,
    objectives_completed: objs.filter((o) => o.completed).length,
    objectives_total: objs.length,
    hints_revealed: [],
    hints_total: 3,
    stats: { ...ZERO_STATS },
    autonomy: { ...ZERO_AUTONOMY },
    ...overrides,
  }
}

export function levelInfo(overrides: Partial<LevelInfo> = {}): LevelInfo {
  return {
    level: 2,
    title: 'Explorador',
    xp_total: 300,
    current_level_min_xp: 200,
    next_level_xp: 500,
    next_level_title: 'Operador',
    xp_to_next: 200,
    progress: 0.33,
    is_max: false,
    ...overrides,
  }
}

export function completionSummary(overrides: Partial<CompletionSummary> = {}): CompletionSummary {
  return {
    xp_awarded: 100,
    reward_status: 'granted',
    xp_total: 300,
    level: levelInfo(),
    level_up: true,
    previous_level: 1,
    achievements_unlocked: [{ id: 'primer-paso', title: 'Primer paso', description: 'Completa una misión' }],
    elapsed_seconds: 125,
    stats: { ...ZERO_STATS, commands_total: 3, commands_success: 2, commands_failed: 1 },
    next_mission: { id: 'm02-explorador', title: 'Explorador', status: 'available' },
    ...overrides,
  }
}

export function validation(overrides: Partial<ValidationResponse> = {}): ValidationResponse {
  return {
    completed: false,
    already_completed: false,
    objectives: objectives(),
    objectives_completed: 0,
    objectives_total: 2,
    summary: null,
    ...overrides,
  }
}

export function hintResponse(count: number): HintResponse {
  const texts = ['Piensa en la carpeta en la que estás.', 'Busca un comando de la ayuda.', 'Usa la sintaxis general.']
  return {
    hints_revealed: texts.slice(0, count).map((text, index) => ({ level: index + 1, text })),
    hints_total: 3,
  }
}

/** Respuesta de execute con objetivos (por defecto, ninguno cumplido). */
export function missionExecute(
  completed: boolean[] = [false, false],
  overrides: Partial<LabExecuteResponse> = {},
): MissionExecuteFixture {
  const objs = objectives(completed)
  const done = objs.filter((o) => o.completed).length
  return {
    execution: executeResponse(overrides),
    objectives: objs,
    objectives_completed: done,
    objectives_total: objs.length,
    all_objectives_met: done === objs.length,
  }
}

export const ZERO_PERFORMANCE: PerformanceSummary = {
  attempts_total: 0,
  attempts_completed: 0,
  attempts_abandoned: 0,
  attempts_expired: 0,
  replays: 0,
  commands_total: 0,
  commands_success: 0,
  command_success_rate: null,
  syntax_errors: 0,
  invalid_operations: 0,
  help_requests: 0,
  hints_used: 0,
  average_completion_seconds: null,
}

export function progressOverview(overrides: Partial<ProgressOverview> = {}): ProgressOverview {
  return {
    xp_total: 300,
    level: levelInfo(),
    missions_completed: 2,
    missions_total: 12,
    missions_pending: 10,
    achievements_earned: 1,
    achievements_total: 6,
    active_attempt_id: null,
    performance: { ...ZERO_PERFORMANCE, attempts_total: 3, commands_total: 10, commands_success: 8 },
    ...overrides,
  }
}

export function historyItem(overrides: Partial<AttemptHistoryItem> = {}): AttemptHistoryItem {
  return {
    attempt_id: 'att-h1',
    mission_id: 'm01-primera-terminal',
    mission_title: 'Primera terminal',
    status: 'completed',
    attempt_number: 1,
    is_replay: false,
    started_at: MISSION_NOW,
    ended_at: MISSION_NOW,
    elapsed_seconds: 120,
    commands_total: 4,
    commands_success: 3,
    commands_failed: 1,
    syntax_errors: 0,
    invalid_operations: 0,
    restarts: 0,
    validation_requests: 1,
    objectives_completed: 2,
    objectives_total: 2,
    help_requests: 0,
    hints_used: 1,
    ...overrides,
  }
}

export function achievement(overrides: Partial<AchievementItem> = {}): AchievementItem {
  return {
    id: 'primer-paso',
    title: 'Primer paso',
    description: 'Completa una misión',
    earned: false,
    earned_at: null,
    ...overrides,
  }
}

interface MissionExecuteFixture {
  execution: LabExecuteResponse
  objectives: { key: string; description: string; completed: boolean }[]
  objectives_completed: number
  objectives_total: number
  all_objectives_met: boolean
}
