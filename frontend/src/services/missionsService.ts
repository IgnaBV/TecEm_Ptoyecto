import {
  isActiveAttemptResponse,
  isAttemptView,
  isHintResponse,
  isMissionCatalogResponse,
  isMissionDetail,
  isMissionExecuteResponse,
  isValidationResponse,
  type ActiveAttemptConflict,
  type AttemptView,
  type HintResponse,
  type MissionCatalogResponse,
  type MissionDetail,
  type MissionExecuteResponse,
  type ValidationResponse,
} from '../types/missions.ts'
import { ApiError, apiClient } from './apiClient.ts'
import { describeLabError } from './labService.ts'

/** Códigos de error del contrato de misiones (§10.1). */
export const MISSION_LOCKED = 'mission_locked'
export const MISSION_NOT_FOUND = 'mission_not_found'
export const ACTIVE_ATTEMPT_EXISTS = 'active_attempt_exists'
export const ATTEMPT_NOT_ACTIVE = 'attempt_not_active'
export const ASSISTANCE_CONFIRMATION_REQUIRED = 'assistance_confirmation_required'
export const MISSION_RATE_LIMITED = 'mission_rate_limited'

/** Texto para el 409 `attempt_not_active` (en misiones y en el tutor). */
export const ATTEMPT_NOT_ACTIVE_MESSAGE = 'Este intento ya no está activo.'

const MISSIONS_PREFIX = '/missions'

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato de misiones`, {
      kind: 'parse',
      url: path,
      body: data,
    })
  }
  return data
}

function attemptPath(attemptId: string, suffix = ''): string {
  return `${MISSIONS_PREFIX}/attempts/${encodeURIComponent(attemptId)}${suffix}`
}

/** GET /missions: catálogo por capítulos (con estado si hay sesión). */
export async function getCatalog(signal?: AbortSignal): Promise<MissionCatalogResponse> {
  const path = MISSIONS_PREFIX
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isMissionCatalogResponse, path)
}

/** GET /missions/{id} */
export async function getMission(missionId: string, signal?: AbortSignal): Promise<MissionDetail> {
  const path = `${MISSIONS_PREFIX}/${encodeURIComponent(missionId)}`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isMissionDetail, path)
}

/**
 * POST /missions/{id}/start: crea el intento (201) o devuelve el activo de la misma
 * misión (200). Lanza ApiError con 403 `mission_locked` o 409 `active_attempt_exists`.
 */
export async function startMission(missionId: string, signal?: AbortSignal): Promise<AttemptView> {
  const path = `${MISSIONS_PREFIX}/${encodeURIComponent(missionId)}/start`
  const data = await apiClient.post(path, undefined, signal ? { signal } : {})
  return ensure(data, isAttemptView, path)
}

/** GET /missions/active: intento activo del estudiante o `null`. */
export async function getActiveAttempt(signal?: AbortSignal): Promise<AttemptView | null> {
  const path = `${MISSIONS_PREFIX}/active`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isActiveAttemptResponse, path).attempt
}

/** GET /missions/attempts/{id} */
export async function getAttempt(attemptId: string, signal?: AbortSignal): Promise<AttemptView> {
  const path = attemptPath(attemptId)
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isAttemptView, path)
}

/** POST /missions/attempts/{id}/execute: ejecuta en el entorno de la misión. No completa nada. */
export async function executeMissionCommand(
  attemptId: string,
  command: string,
  signal?: AbortSignal,
): Promise<MissionExecuteResponse> {
  const path = attemptPath(attemptId, '/execute')
  const data = await apiClient.post(path, { command }, signal ? { signal } : {})
  return ensure(data, isMissionExecuteResponse, path)
}

/** POST /missions/attempts/{id}/validate: el backend decide si la misión está completada. */
export async function validateAttempt(attemptId: string, signal?: AbortSignal): Promise<ValidationResponse> {
  const path = attemptPath(attemptId, '/validate')
  const data = await apiClient.post(path, undefined, signal ? { signal } : {})
  return ensure(data, isValidationResponse, path)
}

/**
 * POST /missions/attempts/{id}/hint: revela la siguiente pista (idempotente por nivel).
 * Con `acceptAssistance` confirma que la pista cuesta la bonificación por autonomía
 * (contrato Fase 6.1 §5). Sin confirmación, un 409 `assistance_confirmation_required`.
 */
export async function requestHint(
  attemptId: string,
  options: { acceptAssistance?: boolean } = {},
  signal?: AbortSignal,
): Promise<HintResponse> {
  const path = attemptPath(attemptId, '/hint')
  const body = options.acceptAssistance === true ? { accept_assistance: true } : undefined
  const data = await apiClient.post(path, body, signal ? { signal } : {})
  return ensure(data, isHintResponse, path)
}

/** POST /missions/attempts/{id}/restart: reconstruye el entorno con el estado inicial. */
export async function restartAttempt(attemptId: string, signal?: AbortSignal): Promise<AttemptView> {
  const path = attemptPath(attemptId, '/restart')
  const data = await apiClient.post(path, undefined, signal ? { signal } : {})
  return ensure(data, isAttemptView, path)
}

/** POST /missions/attempts/{id}/abandon: sin XP. Es idempotente. */
export async function abandonAttempt(attemptId: string, signal?: AbortSignal): Promise<AttemptView> {
  const path = attemptPath(attemptId, '/abandon')
  const data = await apiClient.post(path, undefined, signal ? { signal } : {})
  return ensure(data, isAttemptView, path)
}

/** Código del error (`detail.code`), si lo hay. */
export function missionErrorCode(error: unknown): string | null {
  const detail = errorDetail(error)
  return typeof detail?.['code'] === 'string' ? detail['code'] : null
}

function errorDetail(error: unknown): Record<string, unknown> | null {
  if (!(error instanceof ApiError) || typeof error.body !== 'object' || error.body === null) return null
  const detail = (error.body as Record<string, unknown>)['detail']
  return typeof detail === 'object' && detail !== null ? (detail as Record<string, unknown>) : null
}

/**
 * 409 `active_attempt_exists` al iniciar otra misión: devuelve el intento activo
 * que lo impide (o `null` si el error es otro).
 */
export function activeAttemptConflict(error: unknown): ActiveAttemptConflict | null {
  if (missionErrorCode(error) !== ACTIVE_ATTEMPT_EXISTS) return null
  const detail = errorDetail(error)
  const activeId = detail?.['active_attempt_id']
  const missionId = detail?.['mission_id']
  if (typeof activeId !== 'string' || typeof missionId !== 'string') return null
  return { active_attempt_id: activeId, mission_id: missionId }
}

/** 403 `mission_locked`: faltan prerrequisitos. */
export function isMissionLockedError(error: unknown): boolean {
  return missionErrorCode(error) === MISSION_LOCKED
}

/** 409 `attempt_not_active`: el intento ya no está activo (completado, abandonado o caducado). */
export function isAttemptNotActiveError(error: unknown): boolean {
  return missionErrorCode(error) === ATTEMPT_NOT_ACTIVE
}

/** 409 `assistance_confirmation_required`: la pista necesita confirmar la ayuda sobre la misión. */
export function isAssistanceConfirmationRequiredError(error: unknown): boolean {
  return missionErrorCode(error) === ASSISTANCE_CONFIRMATION_REQUIRED
}

/** 429 `mission_rate_limited`: demasiados inicios de misión en la última hora. */
export function isMissionRateLimitedError(error: unknown): boolean {
  return missionErrorCode(error) === MISSION_RATE_LIMITED
}

/** Mensaje en español para cualquier error de misiones. */
export function describeMissionError(error: unknown): string {
  return describeLabError(error)
}
