/** Tipos del contrato GET /api/v1/health (docs/CONTRACT_PHASE1.md). */

export type HealthStatus = 'ok' | 'degraded'
export type DatabaseStatus = 'ok' | 'error'

export interface DatabaseHealth {
  status: DatabaseStatus
  engine: string
}

export interface HealthResponse {
  status: HealthStatus
  app: string
  version: string
  environment: string
  database: DatabaseHealth
  /** ISO 8601 UTC */
  timestamp: string
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** Comprueba en tiempo de ejecución que un JSON cumple la forma del contrato. */
export function isHealthResponse(value: unknown): value is HealthResponse {
  if (!isRecord(value)) return false
  const db = value['database']
  return (
    (value['status'] === 'ok' || value['status'] === 'degraded') &&
    typeof value['app'] === 'string' &&
    typeof value['version'] === 'string' &&
    typeof value['environment'] === 'string' &&
    typeof value['timestamp'] === 'string' &&
    isRecord(db) &&
    (db['status'] === 'ok' || db['status'] === 'error') &&
    typeof db['engine'] === 'string'
  )
}
