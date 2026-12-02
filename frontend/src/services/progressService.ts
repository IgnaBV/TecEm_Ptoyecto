import {
  isAchievementsResponse,
  isAttemptHistoryPage,
  isPerformanceResponse,
  isProgressOverview,
  isXpPage,
  type AchievementsResponse,
  type AttemptHistoryPage,
  type PerformanceResponse,
  type ProgressOverview,
  type XpPage,
} from '../types/progress.ts'
import { ApiError, apiClient } from './apiClient.ts'

const PROGRESS_PREFIX = '/progress/me'

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato de progreso`, {
      kind: 'parse',
      url: path,
      body: data,
    })
  }
  return data
}

function pageQuery(limit: number, offset: number): string {
  return new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString()
}

/** GET /progress/me: XP, nivel, misiones, logros y rendimiento básico. */
export async function getProgress(signal?: AbortSignal): Promise<ProgressOverview> {
  const data = await apiClient.get(PROGRESS_PREFIX, signal ? { signal } : {})
  return ensure(data, isProgressOverview, PROGRESS_PREFIX)
}

/** GET /progress/me/history: intentos del más reciente al más antiguo. */
export async function getHistory(
  { limit = 20, offset = 0 }: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<AttemptHistoryPage> {
  const path = `${PROGRESS_PREFIX}/history?${pageQuery(limit, offset)}`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isAttemptHistoryPage, path)
}

/** GET /progress/me/achievements: todos los logros, con los obtenidos marcados. */
export async function getAchievements(signal?: AbortSignal): Promise<AchievementsResponse> {
  const path = `${PROGRESS_PREFIX}/achievements`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isAchievementsResponse, path)
}

/** GET /progress/me/xp: libro de experiencia. */
export async function getXp(
  { limit = 20, offset = 0 }: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<XpPage> {
  const path = `${PROGRESS_PREFIX}/xp?${pageQuery(limit, offset)}`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isXpPage, path)
}

/** GET /progress/me/performance: resumen y características del modelo adaptativo. */
export async function getPerformance(signal?: AbortSignal): Promise<PerformanceResponse> {
  const path = `${PROGRESS_PREFIX}/performance`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isPerformanceResponse, path)
}
