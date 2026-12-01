import { isHealthResponse, type HealthResponse } from '../types/health.ts'
import { ApiError, apiClient } from './apiClient.ts'

export type HealthCheckResult =
  | { kind: 'online'; data: HealthResponse }
  | { kind: 'degraded'; data: HealthResponse }

/**
 * Consulta GET /health.
 * - 200 con status "ok" y BD "ok"            → online
 * - 200/503 con status "degraded" (cuerpo válido) → degraded
 * - Cualquier otro caso                       → lanza ApiError
 */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthCheckResult> {
  let data: unknown
  try {
    data = await apiClient.get('/health', signal ? { signal } : {})
  } catch (error) {
    // El contrato devuelve 503 con el mismo cuerpo cuando la base de datos falla.
    if (error instanceof ApiError && error.kind === 'http' && isHealthResponse(error.body)) {
      return { kind: 'degraded', data: error.body }
    }
    throw error
  }

  if (!isHealthResponse(data)) {
    throw new ApiError('La respuesta de /health no cumple el contrato', {
      kind: 'parse',
      url: '/health',
      body: data,
    })
  }

  const degraded = data.status === 'degraded' || data.database.status !== 'ok'
  return degraded ? { kind: 'degraded', data } : { kind: 'online', data }
}
