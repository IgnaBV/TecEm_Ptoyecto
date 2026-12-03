import {
  toTutorResponse,
  toTutorSuggestions,
  type TutorMessageRequest,
  type TutorResponse,
  type TutorSuggestionsResponse,
} from '../types/tutor.ts'
import type { LabCredentials } from '../types/lab.ts'
import { ApiError, apiClient } from './apiClient.ts'
import { describeLabError, isInvalidSessionError, labAuthHeaders, labErrorCode } from './labService.ts'
import { ATTEMPT_NOT_ACTIVE_MESSAGE, isAttemptNotActiveError } from './missionsService.ts'

/** Códigos de error propios del tutor (contrato §3). */
export const TUTOR_RATE_LIMITED = 'tutor_rate_limited'
export const EXECUTION_NOT_FOUND = 'execution_not_found'

export const RATE_LIMITED_MESSAGE =
  'Has hecho muchas consultas seguidas. Espera un minuto y vuelve a intentarlo.'
export const EXECUTION_NOT_FOUND_MESSAGE =
  'No encontré esa ejecución en tu entorno. Vuelve a ejecutar el comando y pide la explicación de nuevo.'
export const TUTOR_OFFLINE_MESSAGE = 'No se pudo conectar con el tutor. Comprueba la conexión y vuelve a intentarlo.'

/** El tutor puede tardar algo más que el resto de endpoints (inferencia del modelo). */
const TUTOR_TIMEOUT_MS = 15000

function tutorPath(sessionId: string, suffix: string): string {
  return `/lab/sessions/${encodeURIComponent(sessionId)}/tutor${suffix}`
}

function authOptions(credentials: LabCredentials, signal?: AbortSignal) {
  const headers = labAuthHeaders(credentials)
  return signal ? { headers, signal, timeoutMs: TUTOR_TIMEOUT_MS } : { headers, timeoutMs: TUTOR_TIMEOUT_MS }
}

function ensure<T>(data: unknown, normalize: (value: unknown) => T | null, path: string): T {
  const value = normalize(data)
  if (value === null) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato del tutor`, { kind: 'parse', url: path, body: data })
  }
  return value
}

/** POST …/tutor/message con `{message}` (modelo) o `{topic}` (ayuda rápida). */
export async function sendTutorMessage(
  credentials: LabCredentials,
  request: TutorMessageRequest,
  signal?: AbortSignal,
): Promise<TutorResponse> {
  const path = tutorPath(credentials.sessionId, '/message')
  const data = await apiClient.post(path, request, authOptions(credentials, signal))
  return ensure(data, toTutorResponse, path)
}

/**
 * POST …/tutor/explain-error; con `null` el backend usa el último error reciente.
 * Con `acceptAssistance` pide además la orientación sobre el objetivo ("Ver cómo avanzar").
 */
export async function explainTutorError(
  credentials: LabCredentials,
  executionId: string | null,
  signal?: AbortSignal,
  options: { acceptAssistance?: boolean } = {},
): Promise<TutorResponse> {
  const path = tutorPath(credentials.sessionId, '/explain-error')
  const body =
    options.acceptAssistance === true
      ? { execution_id: executionId, accept_assistance: true }
      : { execution_id: executionId }
  const data = await apiClient.post(path, body, authOptions(credentials, signal))
  return ensure(data, toTutorResponse, path)
}

/** GET …/tutor/suggestions (no cuenta para el límite de peticiones). */
export async function getTutorSuggestions(
  credentials: LabCredentials,
  signal?: AbortSignal,
): Promise<TutorSuggestionsResponse> {
  const path = tutorPath(credentials.sessionId, '/suggestions')
  const data = await apiClient.get(path, authOptions(credentials, signal))
  return ensure(data, toTutorSuggestions, path)
}

export function isRateLimitedError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.kind === 'http' &&
    error.status === 429 &&
    (labErrorCode(error) ?? TUTOR_RATE_LIMITED) === TUTOR_RATE_LIMITED
  )
}

export function isExecutionNotFoundError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404 && labErrorCode(error) === EXECUTION_NOT_FOUND
}

/** 401/403/404 de sesión (no un 404 de ejecución): la sesión del laboratorio ya no sirve. */
export function isTutorSessionError(error: unknown): boolean {
  return isInvalidSessionError(error) && !isExecutionNotFoundError(error)
}

/** Sin conexión con el backend (red o tiempo de espera). */
export function isTutorOfflineError(error: unknown): boolean {
  return error instanceof ApiError && (error.kind === 'network' || error.kind === 'timeout')
}

/** Mensaje legible en español para cualquier fallo del tutor. */
export function describeTutorError(error: unknown): string {
  if (isRateLimitedError(error)) return RATE_LIMITED_MESSAGE
  if (isExecutionNotFoundError(error)) return EXECUTION_NOT_FOUND_MESSAGE
  if (isAttemptNotActiveError(error)) return ATTEMPT_NOT_ACTIVE_MESSAGE
  if (error instanceof ApiError && error.kind === 'network') return TUTOR_OFFLINE_MESSAGE
  return describeLabError(error)
}
