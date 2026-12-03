import {
  isBuilderMeta,
  isChallengeAttempt,
  isChallengeDetail,
  isChallengeExecuteResult,
  isChallengeValidateResult,
  isClassAnalytics,
  isGeneratedChallenge,
  isClassDetail,
  isClassList,
  isClassRanking,
  isMyTeacherStatus,
  isTeacherRequest,
  isTeacherRequestList,
  type BuilderMeta,
  type ChallengeAttempt,
  type ChallengeDetail,
  type ChallengeExecuteResult,
  type ChallengeSpecInput,
  type ChallengeValidateResult,
  type ClassAnalytics,
  type ClassDetail,
  type ClassList,
  type ClassRanking,
  type GenerateChallengeInput,
  type GeneratedChallenge,
  type MyTeacherStatus,
  type ScheduleInput,
  type TeacherRequest,
} from '../types/classroom.ts'
import { ApiError, apiClient } from './apiClient.ts'

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato`, { kind: 'parse', url: path, body: data })
  }
  return data
}

const opts = (signal?: AbortSignal) => (signal ? { signal } : {})

async function get<T>(path: string, guard: (v: unknown) => v is T, signal?: AbortSignal): Promise<T> {
  return ensure(await apiClient.get(path, opts(signal)), guard, path)
}

async function post<T>(path: string, body: unknown, guard: (v: unknown) => v is T, signal?: AbortSignal): Promise<T> {
  return ensure(await apiClient.post(path, body ?? {}, opts(signal)), guard, path)
}

async function patch<T>(path: string, body: unknown, guard: (v: unknown) => v is T): Promise<T> {
  return ensure(await apiClient.patch(path, body), guard, path)
}

// Cuentas docentes ----------------------------------------------------------
export const getTeacherStatus = (signal?: AbortSignal): Promise<MyTeacherStatus> =>
  get('/teachers/me', isMyTeacherStatus, signal)
export const requestTeacher = (message: string): Promise<MyTeacherStatus> =>
  post('/teachers/request', { message }, isMyTeacherStatus)
export const listTeacherRequests = async (signal?: AbortSignal): Promise<TeacherRequest[]> =>
  (await get('/admin/teacher-requests', isTeacherRequestList, signal)).items
export const decideTeacherRequest = (id: number, approve: boolean): Promise<TeacherRequest> =>
  post(`/admin/teacher-requests/${id}/${approve ? 'approve' : 'reject'}`, {}, isTeacherRequest)

// Clases --------------------------------------------------------------------
export const listClasses = (signal?: AbortSignal): Promise<ClassList> => get('/classes', isClassList, signal)
export const getBuilderMeta = (signal?: AbortSignal): Promise<BuilderMeta> =>
  get('/classes/meta', isBuilderMeta, signal)
export const createClass = (name: string, description: string): Promise<ClassDetail> =>
  post('/classes', { name, description }, isClassDetail)
export const joinClass = (code: string): Promise<ClassDetail> => post('/classes/join', { code }, isClassDetail)
export const getClass = (id: string, signal?: AbortSignal): Promise<ClassDetail> =>
  get(`/classes/${encodeURIComponent(id)}`, isClassDetail, signal)
export const updateClass = (
  id: string,
  changes: Partial<{
    name: string
    description: string
    invite_enabled: boolean
    adaptive_enabled: boolean
    status: 'active' | 'archived'
  }>,
): Promise<ClassDetail> => patch(`/classes/${encodeURIComponent(id)}`, changes, isClassDetail)
export const regenerateInviteCode = (id: string): Promise<ClassDetail> =>
  post(`/classes/${encodeURIComponent(id)}/invite-code`, {}, isClassDetail)
export async function leaveClass(id: string): Promise<void> {
  await apiClient.post(`/classes/${encodeURIComponent(id)}/leave`, {})
}
export async function removeMember(id: string, username: string): Promise<void> {
  await apiClient.post(`/classes/${encodeURIComponent(id)}/members/${encodeURIComponent(username)}/remove`, {})
}
export const getClassRanking = (id: string, signal?: AbortSignal): Promise<ClassRanking> =>
  get(`/classes/${encodeURIComponent(id)}/ranking`, isClassRanking, signal)
export const getClassAnalytics = (id: string, signal?: AbortSignal): Promise<ClassAnalytics> =>
  get(`/classes/${encodeURIComponent(id)}/analytics`, isClassAnalytics, signal)

// Retos ---------------------------------------------------------------------
const challengePath = (classId: string, challengeId?: string) =>
  `/classes/${encodeURIComponent(classId)}/challenges${challengeId ? `/${encodeURIComponent(challengeId)}` : ''}`

export const createChallenge = (
  classId: string,
  spec: ChallengeSpecInput,
  schedule: ScheduleInput,
): Promise<ChallengeDetail> => post(challengePath(classId), { spec, schedule }, isChallengeDetail)
export const updateChallenge = (
  classId: string,
  challengeId: string,
  spec: ChallengeSpecInput,
  schedule: ScheduleInput,
): Promise<ChallengeDetail> => patch(challengePath(classId, challengeId), { spec, schedule }, isChallengeDetail)
export const getChallenge = (classId: string, challengeId: string, signal?: AbortSignal): Promise<ChallengeDetail> =>
  get(challengePath(classId, challengeId), isChallengeDetail, signal)
export const publishChallenge = (classId: string, challengeId: string): Promise<ChallengeDetail> =>
  post(`${challengePath(classId, challengeId)}/publish`, {}, isChallengeDetail)
export const archiveChallenge = (classId: string, challengeId: string): Promise<ChallengeDetail> =>
  post(`${challengePath(classId, challengeId)}/archive`, {}, isChallengeDetail)
/** Genera un reto en el servidor sin guardarlo: el resultado solo se carga en el constructor. */
export const generateChallenge = (
  classId: string,
  input: GenerateChallengeInput,
  signal?: AbortSignal,
): Promise<GeneratedChallenge> =>
  post(`${challengePath(classId)}/generate`, input, isGeneratedChallenge, signal)
export const startChallenge = (classId: string, challengeId: string, preview = false): Promise<ChallengeAttempt> =>
  post(`${challengePath(classId, challengeId)}/start`, { preview }, isChallengeAttempt)

// Intentos ------------------------------------------------------------------
const attemptPath = (id: string, suffix = '') => `/challenge-attempts/${encodeURIComponent(id)}${suffix}`

export const getChallengeAttempt = (id: string, signal?: AbortSignal): Promise<ChallengeAttempt> =>
  get(attemptPath(id), isChallengeAttempt, signal)
export const executeChallengeCommand = (id: string, command: string): Promise<ChallengeExecuteResult> =>
  post(attemptPath(id, '/execute'), { command }, isChallengeExecuteResult)
export const requestChallengeHint = (id: string): Promise<ChallengeAttempt> =>
  post(attemptPath(id, '/hint'), {}, isChallengeAttempt)
export const validateChallenge = (id: string): Promise<ChallengeValidateResult> =>
  post(attemptPath(id, '/validate'), {}, isChallengeValidateResult)
export const abandonChallenge = (id: string): Promise<ChallengeAttempt> =>
  post(attemptPath(id, '/abandon'), {}, isChallengeAttempt)

/** Código del error de la API (`detail.code`), si lo hay. */
export function apiErrorCode(error: unknown): string | null {
  if (!(error instanceof ApiError) || typeof error.body !== 'object' || error.body === null) return null
  const detail = (error.body as Record<string, unknown>)['detail']
  if (typeof detail === 'object' && detail !== null && typeof (detail as Record<string, unknown>)['code'] === 'string') {
    return (detail as Record<string, string>)['code'] ?? null
  }
  return null
}
