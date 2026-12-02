import {
  isLabCommandsResponse,
  isLabErrorDetail,
  isLabExecuteResponse,
  isLabFilesystem,
  isLabHistoryPage,
  isLabSessionCreated,
  isLabSessionState,
  type LabCommandsResponse,
  type LabCredentials,
  type LabExecuteResponse,
  type LabFilesystem,
  type LabHistoryPage,
  type LabSessionCreated,
  type LabSessionState,
} from '../types/lab.ts'
import { ApiError, apiClient } from './apiClient.ts'

/** Cabecera de autorización de las sesiones anónimas del laboratorio (contrato §7). */
export const LAB_TOKEN_HEADER = 'X-Lab-Token'

const LAB_PREFIX = '/lab'

function sessionPath(sessionId: string, suffix = ''): string {
  return `${LAB_PREFIX}/sessions/${encodeURIComponent(sessionId)}${suffix}`
}

/** Cabecera X-Lab-Token para laboratorios de invitado; los personales no envían ninguna. */
export function labAuthHeaders(credentials: LabCredentials): Record<string, string> {
  return credentials.token === null ? {} : { [LAB_TOKEN_HEADER]: credentials.token }
}

function authOptions(credentials: LabCredentials, signal?: AbortSignal) {
  const headers = labAuthHeaders(credentials)
  return signal ? { headers, signal } : { headers }
}

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato del laboratorio`, {
      kind: 'parse',
      url: path,
      body: data,
    })
  }
  return data
}

/** POST /lab/sessions → crea una sesión anónima (el token solo llega aquí). */
export async function createSession(signal?: AbortSignal): Promise<LabSessionCreated> {
  const path = `${LAB_PREFIX}/sessions`
  const data = await apiClient.post(path, undefined, signal ? { signal } : {})
  return ensure(data, isLabSessionCreated, path)
}

/** GET /lab/sessions/{id} */
export async function getSession(credentials: LabCredentials, signal?: AbortSignal): Promise<LabSessionState> {
  const path = sessionPath(credentials.sessionId)
  const data = await apiClient.get(path, authOptions(credentials, signal))
  return ensure(data, isLabSessionState, path)
}

/** POST /lab/sessions/{id}/execute — responde 200 aunque el comando falle. */
export async function executeCommand(
  credentials: LabCredentials,
  command: string,
  signal?: AbortSignal,
): Promise<LabExecuteResponse> {
  const path = sessionPath(credentials.sessionId, '/execute')
  const data = await apiClient.post(path, { command }, authOptions(credentials, signal))
  return ensure(data, isLabExecuteResponse, path)
}

/** GET /lab/sessions/{id}/filesystem */
export async function getFilesystem(credentials: LabCredentials, signal?: AbortSignal): Promise<LabFilesystem> {
  const path = sessionPath(credentials.sessionId, '/filesystem')
  const data = await apiClient.get(path, authOptions(credentials, signal))
  return ensure(data, isLabFilesystem, path)
}

/** GET /lab/sessions/{id}/history?limit&offset (del más reciente al más antiguo). */
export async function getHistory(
  credentials: LabCredentials,
  { limit = 50, offset = 0 }: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<LabHistoryPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  const path = sessionPath(credentials.sessionId, `/history?${query.toString()}`)
  const data = await apiClient.get(path, authOptions(credentials, signal))
  return ensure(data, isLabHistoryPage, path)
}

/** GET /lab/commands (no requiere sesión). */
export async function getCommands(signal?: AbortSignal): Promise<LabCommandsResponse> {
  const path = `${LAB_PREFIX}/commands`
  const data = await apiClient.get(path, signal ? { signal } : {})
  const { commands } = ensure(data, isLabCommandsResponse, path)
  return {
    commands: commands.map((command) => ({
      ...command,
      examples: Array.isArray(command.examples) ? command.examples.filter((e) => typeof e === 'string') : [],
      notes: Array.isArray(command.notes) ? command.notes.filter((n) => typeof n === 'string') : [],
      related_intent: typeof command.related_intent === 'string' ? command.related_intent : null,
    })),
  }
}

/** POST /lab/sessions/{id}/reset con confirmación explícita. */
export async function resetSession(credentials: LabCredentials, signal?: AbortSignal): Promise<LabSessionState> {
  const path = sessionPath(credentials.sessionId, '/reset')
  const data = await apiClient.post(path, { confirm: true }, authOptions(credentials, signal))
  return ensure(data, isLabSessionState, path)
}

const LAB_ME_PATH = `${LAB_PREFIX}/me`

/** GET /lab/me: laboratorio personal activo de la cuenta (cookie y CSRF, sin X-Lab-Token). */
export async function getPersonalLab(signal?: AbortSignal): Promise<LabSessionState> {
  const data = await apiClient.get(LAB_ME_PATH, signal ? { signal } : {})
  return ensure(data, isLabSessionState, LAB_ME_PATH)
}

/** POST /lab/me: crea el laboratorio personal, o devuelve el activo (idempotente). */
export async function createPersonalLab(signal?: AbortSignal): Promise<LabSessionState> {
  const data = await apiClient.post(LAB_ME_PATH, undefined, signal ? { signal } : {})
  return ensure(data, isLabSessionState, LAB_ME_PATH)
}

/**
 * POST /lab/sessions/{id}/claim: vincula el laboratorio anónimo (X-Lab-Token) a la cuenta.
 * Con `replaceActive` archiva el personal activo anterior en lugar de devolver 409.
 */
export async function claimGuestLab(
  guest: { sessionId: string; token: string },
  replaceActive: boolean,
  signal?: AbortSignal,
): Promise<LabSessionState> {
  const path = sessionPath(guest.sessionId, '/claim')
  const data = await apiClient.post(path, { replace_active: replaceActive }, authOptions(guest, signal))
  return ensure(data, isLabSessionState, path)
}

/** 401, 403 o 404: la sesión guardada ya no sirve y hay que crear otra (contrato §7). */
export function isInvalidSessionError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.kind === 'http' &&
    (error.status === 401 || error.status === 403 || error.status === 404)
  )
}

/** Código del error del contrato (`detail.code`), si lo hay. */
export function labErrorCode(error: unknown): string | null {
  if (!(error instanceof ApiError) || typeof error.body !== 'object' || error.body === null) return null
  const detail = (error.body as Record<string, unknown>)['detail']
  return isLabErrorDetail(detail) ? detail.code : null
}

/** 404 del laboratorio personal: la cuenta todavía no tiene uno activo. */
export function isMissingPersonalLabError(error: unknown): boolean {
  return error instanceof ApiError && error.kind === 'http' && error.status === 404
}

/** Mensaje legible en español para cualquier error del laboratorio. */
export function describeLabError(error: unknown): string {
  if (error instanceof ApiError) {
    const body = error.body
    if (typeof body === 'object' && body !== null) {
      const detail = (body as Record<string, unknown>)['detail']
      if (isLabErrorDetail(detail)) return detail.message
    }
    switch (error.kind) {
      case 'network':
        return 'No se pudo conectar con el servidor del laboratorio.'
      case 'timeout':
        return 'El servidor del laboratorio no respondió a tiempo.'
      case 'http':
        return `El servidor respondió con un error HTTP ${error.status ?? 'desconocido'}.`
      case 'parse':
        return 'El servidor respondió con un formato inesperado.'
      case 'aborted':
        return 'La petición se canceló.'
    }
  }
  if (error instanceof Error && error.message) return error.message
  return 'Error desconocido en el laboratorio.'
}
