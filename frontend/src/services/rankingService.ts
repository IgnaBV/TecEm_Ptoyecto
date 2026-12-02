import {
  isAdaptiveOverview,
  isAnalyticsResponse,
  isRankingResponse,
  type AdaptiveOverview,
  type AnalyticsResponse,
  type RankingResponse,
} from '../types/ranking.ts'
import { ApiError, apiClient } from './apiClient.ts'

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato`, { kind: 'parse', url: path, body: data })
  }
  return data
}

/** GET /ranking: clasificación paginada y la posición del estudiante. */
export async function getRanking(
  { limit = 50, offset = 0 }: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<RankingResponse> {
  const path = `/ranking?${new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString()}`
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isRankingResponse, path)
}

/** GET /progress/me/adaptive: bonificación estimada e historial (Fase 7). */
export async function getAdaptiveOverview(signal?: AbortSignal): Promise<AdaptiveOverview> {
  const path = '/progress/me/adaptive'
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isAdaptiveOverview, path)
}

/** GET /progress/me/analytics: series del dashboard (Fase 8). */
export async function getAnalytics(signal?: AbortSignal): Promise<AnalyticsResponse> {
  const path = '/progress/me/analytics'
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isAnalyticsResponse, path)
}
