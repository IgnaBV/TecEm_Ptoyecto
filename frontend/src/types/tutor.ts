/** Tipos del contrato del tutor (docs/CONTRACT_PHASE5.md §3). */

export const TUTOR_STATUSES = ['answered', 'clarification_required', 'out_of_scope', 'model_unavailable'] as const
export type TutorStatus = (typeof TUTOR_STATUSES)[number]

export const TUTOR_RESPONSE_TYPES = [
  'command_recommendation',
  'generic_example',
  'clarification',
  'error_explanation',
  'no_error',
  'abstention',
  'unsupported_command',
  'quick_help',
  'mission_guidance',
  'solution_guidance',
  'assistance_confirmation',
] as const
export type TutorResponseType = (typeof TUTOR_RESPONSE_TYPES)[number]

export const TUTOR_TOPICS = ['commands', 'navigation', 'create'] as const
export type TutorTopic = (typeof TUTOR_TOPICS)[number]

/** Tipo de ayuda pedida al tutor dentro de una misión (contrato Fase 6.1 §1). */
export const TUTOR_ASSISTANCE = ['conceptual', 'contextual', 'solution_request'] as const
export type TutorAssistance = (typeof TUTOR_ASSISTANCE)[number]

/** Longitud máxima de un mensaje (`TUTOR_MAX_MESSAGE_LENGTH`). */
export const TUTOR_MAX_MESSAGE_LENGTH = 300

export interface TutorDiagnosis {
  kind: string
  execution_id: string | null
  raw_input: string
  status: string
  exit_code: number | null
  stderr: string
}

/** `TutorResponse` (§3.4). Nunca incluye probabilidades ni confianza. */
export interface TutorResponse {
  status: TutorStatus
  response_type: TutorResponseType
  source: 'model' | 'rules'
  intent: string | null
  title: string
  message: string
  explanation: string | null
  command: string | null
  syntax: string | null
  example: string | null
  notes: string[]
  warnings: string[]
  missing_parameters: string[]
  candidates: string[]
  can_insert: boolean
  context_used: boolean
  diagnosis: TutorDiagnosis | null
  /** `null` en el laboratorio libre. */
  assistance: TutorAssistance | null
  /** `true` solo si esta respuesta ha hecho perder la bonificación por autonomía. */
  autonomy_affected: boolean
  /** Objetivo al que se refiere la orientación de misión (`null` fuera de misión). */
  objective_key: string | null
  objective_description: string | null
  /** Nivel de la progresión de ayuda del objetivo (1 orientación, 2 comando, 3 sintaxis). */
  assistance_level: AssistanceLevel | null
  /** En un diagnóstico de error: se puede pedir la orientación sobre el objetivo ("Ver cómo avanzar"). */
  assistance_offer: boolean
}

/** Nivel de la progresión de ayuda por objetivo (contrato Fase 6.1 §2). */
export const ASSISTANCE_LEVELS = [1, 2, 3] as const
export type AssistanceLevel = (typeof ASSISTANCE_LEVELS)[number]

/**
 * Petición de POST …/tutor/message: `{message}` (con `accept_assistance` opcional para
 * confirmar la ayuda sobre la misión) o `{topic}`.
 */
export type TutorMessageRequest = { message: string; accept_assistance?: boolean } | { topic: TutorTopic }

export type TutorSuggestion =
  | { id: string; label: string; action: 'explain_error'; execution_id: string | null }
  | { id: string; label: string; action: 'topic'; topic: TutorTopic }

export interface TutorLastError {
  execution_id: string
  raw_input: string
  exit_code: number
}

/** Respuesta de GET …/tutor/suggestions (§3.3). */
export interface TutorSuggestionsResponse {
  model_available: boolean
  model_version: string | null
  current_directory: string | null
  last_error: TutorLastError | null
  suggestions: TutorSuggestion[]
}

// --- Normalización en tiempo de ejecución (no se confía a ciegas en la red) ---

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function includes<T extends string>(list: readonly T[], value: unknown): value is T {
  return typeof value === 'string' && (list as readonly string[]).includes(value)
}

function optionalString(value: unknown): string | null {
  return typeof value === 'string' && value !== '' ? value : null
}

function toAssistanceLevel(value: unknown): AssistanceLevel | null {
  return typeof value === 'number' && (ASSISTANCE_LEVELS as readonly number[]).includes(value)
    ? (value as AssistanceLevel)
    : null
}

function stringList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item !== '') : []
}

function toDiagnosis(value: unknown): TutorDiagnosis | null {
  if (!isRecord(value)) return null
  return {
    kind: typeof value['kind'] === 'string' ? value['kind'] : 'invalid_operation',
    execution_id: optionalString(value['execution_id']),
    raw_input: typeof value['raw_input'] === 'string' ? value['raw_input'] : '',
    status: typeof value['status'] === 'string' ? value['status'] : '',
    exit_code: typeof value['exit_code'] === 'number' ? value['exit_code'] : null,
    stderr: typeof value['stderr'] === 'string' ? value['stderr'] : '',
  }
}

/** Valida y completa un `TutorResponse`; `null` si no cumple el contrato. */
export function toTutorResponse(value: unknown): TutorResponse | null {
  if (!isRecord(value)) return null
  const { status, response_type: responseType, message } = value
  if (!includes(TUTOR_STATUSES, status) || !includes(TUTOR_RESPONSE_TYPES, responseType)) return null
  if (typeof message !== 'string') return null
  const command = optionalString(value['command'])
  return {
    status,
    response_type: responseType,
    source: value['source'] === 'model' ? 'model' : 'rules',
    intent: optionalString(value['intent']),
    title: typeof value['title'] === 'string' ? value['title'] : '',
    message,
    explanation: optionalString(value['explanation']),
    command,
    syntax: optionalString(value['syntax']),
    example: optionalString(value['example']),
    notes: stringList(value['notes']),
    warnings: stringList(value['warnings']),
    missing_parameters: stringList(value['missing_parameters']),
    candidates: stringList(value['candidates']),
    // Solo se puede insertar un comando concreto y validado (§3.4).
    can_insert: value['can_insert'] === true && command !== null,
    context_used: value['context_used'] === true,
    diagnosis: toDiagnosis(value['diagnosis']),
    assistance: includes(TUTOR_ASSISTANCE, value['assistance']) ? value['assistance'] : null,
    autonomy_affected: value['autonomy_affected'] === true,
    objective_key: optionalString(value['objective_key']),
    objective_description: optionalString(value['objective_description']),
    assistance_level: toAssistanceLevel(value['assistance_level']),
    assistance_offer: value['assistance_offer'] === true,
  }
}

function toSuggestion(value: unknown): TutorSuggestion | null {
  if (!isRecord(value)) return null
  const { id, label, action } = value
  if (typeof id !== 'string' || typeof label !== 'string' || label === '') return null
  if (action === 'explain_error') {
    return { id, label, action, execution_id: optionalString(value['execution_id']) }
  }
  if (action === 'topic' && includes(TUTOR_TOPICS, value['topic'])) {
    return { id, label, action, topic: value['topic'] }
  }
  return null
}

function toLastError(value: unknown): TutorLastError | null {
  if (!isRecord(value) || typeof value['execution_id'] !== 'string') return null
  return {
    execution_id: value['execution_id'],
    raw_input: typeof value['raw_input'] === 'string' ? value['raw_input'] : '',
    exit_code: typeof value['exit_code'] === 'number' ? value['exit_code'] : 1,
  }
}

/** Valida y completa la respuesta de sugerencias; `null` si no cumple el contrato. */
export function toTutorSuggestions(value: unknown): TutorSuggestionsResponse | null {
  if (!isRecord(value) || typeof value['model_available'] !== 'boolean' || !Array.isArray(value['suggestions'])) {
    return null
  }
  return {
    model_available: value['model_available'],
    model_version: optionalString(value['model_version']),
    current_directory: optionalString(value['current_directory']),
    last_error: toLastError(value['last_error']),
    suggestions: value['suggestions'].map(toSuggestion).filter((item): item is TutorSuggestion => item !== null),
  }
}
