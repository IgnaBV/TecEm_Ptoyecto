/** Docentes, clases y retos personalizados (docs/CONTRACT_PHASE8_X.md §9). */
import type { LabExecuteResponse } from './lab.ts'

export type ClassRole = 'teacher' | 'student'
export type TutorMode = 'full' | 'conceptual' | 'off'
export type ChallengeStatus = 'draft' | 'published' | 'archived'
export type Availability = 'open' | 'upcoming' | 'closed'
export type MyChallengeState = 'not_started' | 'active' | 'completed' | 'failed'
export type AttemptStatus = 'active' | 'completed' | 'abandoned' | 'expired'
export type ConditionKind =
  | 'path_exists'
  | 'path_absent'
  | 'file_content_equals'
  | 'cwd_is'
  | 'command_succeeded'
  | 'visited'

export interface TeacherRequest {
  id: number
  status: 'pending' | 'approved' | 'rejected'
  message: string
  created_at: string
  decided_at: string | null
  username: string | null
  display_name: string | null
}

export interface MyTeacherStatus {
  role: string
  is_teacher: boolean
  request: TeacherRequest | null
}

export interface ClassSummary {
  id: string
  name: string
  description: string
  role: ClassRole
  teacher_name: string
  members: number
  challenges: number
  status: string
  invite_code: string | null
}

export interface ClassList {
  is_teacher: boolean
  items: ClassSummary[]
}

export interface ChallengeCard {
  id: string
  title: string
  description: string
  difficulty: number
  base_points: number
  status: ChallengeStatus
  version: number
  published_version: number | null
  availability: Availability
  opens_at: string | null
  due_at: string | null
  max_attempts: number | null
  time_limit_minutes: number | null
  objectives: number
  commands: string[]
  tutor: string
  my_state: MyChallengeState | null
  attempts_used: number | null
  my_points: number | null
  active_attempt_id: string | null
  has_unpublished_changes: boolean | null
}

export interface ClassDetail {
  id: string
  name: string
  description: string
  role: ClassRole
  teacher_name: string
  status: string
  members: number
  invite_code: string | null
  invite_enabled: boolean | null
  adaptive_enabled: boolean
  my_points: number | null
  my_position: number | null
  challenges: ChallengeCard[]
}

export interface ClassRankingEntry {
  position: number
  username: string
  display_name: string
  points: number
  challenges_completed: number
  is_me: boolean
}

export interface ClassRanking {
  total: number
  items: ClassRankingEntry[]
}

export interface LabeledCount {
  label: string
  value: number
}

export interface ChallengeStats {
  challenge_id: string
  title: string
  status: string
  attempts: number
  completions: number
  students_completed: number
  avg_attempts_to_complete: number | null
  avg_time_seconds: number | null
  hardest_objectives: { key: string; description: string; pending_in: number }[]
}

export interface StudentStats {
  username: string
  display_name: string
  points: number
  position: number
  challenges_completed: number
  attempts: number
  commands_total: number
  success_rate: number | null
  hints_used: number
  tutor_requests: number
  last_activity_at: string | null
  needs_support: boolean
}

export interface ClassAnalytics {
  members: number
  active_students: number
  challenges_published: number
  completion_rate: number | null
  success_rate: number | null
  avg_attempts_per_challenge: number | null
  avg_time_seconds: number | null
  hints_used: number
  tutor_requests: number
  top_failed_commands: LabeledCount[]
  score_distribution: LabeledCount[]
  points_timeline: LabeledCount[]
  challenges: ChallengeStats[]
  students: StudentStats[]
}

export interface ConditionSpec {
  kind: ConditionKind
  path?: string | null
  node_type?: 'file' | 'directory' | null
  content?: string | null
  command?: string | null
  target?: string | null
  arg_style?: string | null
}

export interface ConditionView extends ConditionSpec {
  label: string
}

export interface FsEntrySpec {
  path: string
  type: 'file' | 'directory'
  content?: string | null
}

export interface ObjectiveSpecInput {
  key?: string
  description: string
  conditions: ConditionSpec[]
}

/** Especificación editable de un reto (lo que envía el constructor). */
export interface ChallengeSpecInput {
  title: string
  description: string
  instructions: string
  learning_goals: string
  difficulty: number
  base_points: number
  commands: string[]
  initial_fs: FsEntrySpec[]
  objectives: ObjectiveSpecInput[]
  hints: string[]
  assistance: { tutor: TutorMode; autonomy_bonus_pct: number }
}

export interface ScheduleInput {
  opens_at: string | null
  due_at: string | null
  max_attempts: number | null
  time_limit_minutes: number | null
}

export interface ChallengeVersionInfo {
  version: number
  title: string
  published_at: string | null
  created_at: string
}

export interface ChallengeDetail {
  id: string
  class_id: string
  status: ChallengeStatus
  version: number
  published_version: number | null
  role: ClassRole
  title: string
  description: string
  instructions: string
  learning_goals: string
  difficulty: number
  base_points: number
  commands: string[]
  tutor: TutorMode
  autonomy_bonus_pct: number
  hints_total: number
  objectives: { key: string; description: string; conditions: ConditionView[] | null }[]
  availability: Availability
  opens_at: string | null
  due_at: string | null
  max_attempts: number | null
  time_limit_minutes: number | null
  spec: Partial<ChallengeSpecInput> | null
  versions: ChallengeVersionInfo[] | null
}

export interface ObjectiveState {
  key: string
  description: string
  completed: boolean
}

export interface ChallengeAttempt {
  attempt_id: string
  class_id: string
  challenge_id: string
  version: number
  title: string
  instructions: string
  description: string
  status: AttemptStatus
  is_preview: boolean
  attempt_number: number
  lab_session_id: string | null
  started_at: string
  expires_at: string | null
  objectives: ObjectiveState[]
  objectives_completed: number
  objectives_total: number
  hints: string[]
  hints_total: number
  tutor: TutorMode
  autonomy_bonus_pct: number
  commands: string[]
  commands_total: number
  commands_success: number
  commands_failed: number
  points_awarded: number
}

export interface ChallengeExecuteResult {
  execution: LabExecuteResponse
  objectives: ObjectiveState[]
  objectives_completed: number
  objectives_total: number
}

export interface ChallengeAward {
  base_points: number
  autonomy_points: number
  adaptive_points: number
  total: number
  first_completion: boolean
  adaptive_status: string | null
  predicted_attempts: number | null
}

export interface ChallengeValidateResult {
  completed: boolean
  attempt: ChallengeAttempt
  award: ChallengeAward | null
}

/** Tema del generador automático de retos (CONTRACT_PHASE8_4 §2). */
export interface GeneratorTheme {
  id: string
  label: string
  description: string
}

/** Duración del generador: `objectives` es el rango legible, p. ej. "4–5". */
export interface GeneratorLength {
  id: string
  label: string
  objectives: string
}

export interface BuilderMeta {
  condition_kinds: ConditionKind[]
  commands: string[]
  tutor_modes: TutorMode[]
  limits: Record<string, number>
  home: string
  generator_themes: GeneratorTheme[]
  generator_lengths: GeneratorLength[]
}

/** Cuerpo de `POST /classes/{id}/challenges/generate`. `seed: null` elige una semilla al azar. */
export interface GenerateChallengeInput {
  theme: string
  difficulty: number
  length: string
  seed: number | null
}

/** Respuesta del generador: nada se guarda hasta que el docente lo guarda en el constructor. */
export interface GeneratedChallenge {
  spec: ChallengeSpecInput
  reference_solution: string[]
  seed: number
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function hasKeys(value: unknown, keys: readonly string[]): boolean {
  return isRecord(value) && keys.every((key) => key in value)
}

export const isClassList = (v: unknown): v is ClassList =>
  hasKeys(v, ['is_teacher', 'items']) && Array.isArray((v as ClassList).items)
export const isClassDetail = (v: unknown): v is ClassDetail =>
  hasKeys(v, ['id', 'name', 'role', 'challenges']) && Array.isArray((v as ClassDetail).challenges)
export const isClassRanking = (v: unknown): v is ClassRanking =>
  hasKeys(v, ['total', 'items']) && Array.isArray((v as ClassRanking).items)
export const isClassAnalytics = (v: unknown): v is ClassAnalytics =>
  hasKeys(v, ['members', 'students', 'challenges', 'top_failed_commands'])
export const isChallengeDetail = (v: unknown): v is ChallengeDetail =>
  hasKeys(v, ['id', 'class_id', 'title', 'objectives', 'role'])
export const isChallengeAttempt = (v: unknown): v is ChallengeAttempt =>
  hasKeys(v, ['attempt_id', 'status', 'objectives', 'lab_session_id'])
export const isChallengeExecuteResult = (v: unknown): v is ChallengeExecuteResult =>
  hasKeys(v, ['execution', 'objectives', 'objectives_completed'])
export const isChallengeValidateResult = (v: unknown): v is ChallengeValidateResult =>
  hasKeys(v, ['completed', 'attempt', 'award']) && isChallengeAttempt((v as ChallengeValidateResult).attempt)
export const isMyTeacherStatus = (v: unknown): v is MyTeacherStatus => hasKeys(v, ['role', 'is_teacher', 'request'])
export const isTeacherRequestList = (v: unknown): v is { items: TeacherRequest[] } =>
  hasKeys(v, ['items']) && Array.isArray((v as { items: unknown }).items)
export const isTeacherRequest = (v: unknown): v is TeacherRequest => hasKeys(v, ['id', 'status', 'message'])
const isStringFields = (v: unknown, keys: readonly string[]): boolean =>
  hasKeys(v, keys) && keys.every((key) => typeof (v as Record<string, unknown>)[key] === 'string')

export const isGeneratorTheme = (v: unknown): v is GeneratorTheme =>
  isStringFields(v, ['id', 'label', 'description'])
export const isGeneratorLength = (v: unknown): v is GeneratorLength => isStringFields(v, ['id', 'label', 'objectives'])
export const isBuilderMeta = (v: unknown): v is BuilderMeta =>
  hasKeys(v, ['condition_kinds', 'commands', 'tutor_modes', 'limits', 'home', 'generator_themes', 'generator_lengths']) &&
  Array.isArray((v as BuilderMeta).generator_themes) &&
  (v as BuilderMeta).generator_themes.every(isGeneratorTheme) &&
  Array.isArray((v as BuilderMeta).generator_lengths) &&
  (v as BuilderMeta).generator_lengths.every(isGeneratorLength)
export const isGeneratedChallenge = (v: unknown): v is GeneratedChallenge =>
  hasKeys(v, ['spec', 'reference_solution', 'seed']) &&
  hasKeys((v as GeneratedChallenge).spec, ['title', 'objectives', 'initial_fs', 'hints', 'assistance']) &&
  Array.isArray((v as GeneratedChallenge).spec.objectives) &&
  Array.isArray((v as GeneratedChallenge).reference_solution) &&
  (v as GeneratedChallenge).reference_solution.every((line) => typeof line === 'string') &&
  typeof (v as GeneratedChallenge).seed === 'number'
