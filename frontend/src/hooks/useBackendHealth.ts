import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../services/apiClient.ts'
import { fetchHealth } from '../services/healthService.ts'
import type { HealthResponse } from '../types/health.ts'

export type BackendStatus = 'loading' | 'online' | 'degraded' | 'offline'

export interface BackendHealthState {
  status: BackendStatus
  data: HealthResponse | null
  error: string | null
  /** Momento en que terminó la última comprobación (con éxito o con error). */
  lastChecked: Date | null
  retry: () => void
}

export function describeHealthError(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.kind) {
      case 'network':
        return 'No se pudo conectar con el backend. Comprueba que está en ejecución.'
      case 'timeout':
        return error.message
      case 'http':
        return `El backend respondió con un error HTTP ${error.status ?? 'desconocido'}.`
      case 'parse':
        return 'El backend respondió con un formato inesperado.'
      case 'aborted':
        return 'La comprobación se canceló.'
    }
  }
  return 'Error desconocido al comprobar el backend.'
}

interface HealthSnapshot {
  status: BackendStatus
  data: HealthResponse | null
  error: string | null
  lastChecked: Date | null
}

const initialSnapshot: HealthSnapshot = { status: 'loading', data: null, error: null, lastChecked: null }

export function useBackendHealth(): BackendHealthState {
  const [snapshot, setSnapshot] = useState<HealthSnapshot>(initialSnapshot)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    fetchHealth(controller.signal).then(
      (result) => {
        if (controller.signal.aborted) return
        setSnapshot({ status: result.kind, data: result.data, error: null, lastChecked: new Date() })
      },
      (err: unknown) => {
        if (controller.signal.aborted) return
        setSnapshot({ status: 'offline', data: null, error: describeHealthError(err), lastChecked: new Date() })
      },
    )

    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setSnapshot((prev) => ({ ...prev, status: 'loading' }))
    setAttempt((n) => n + 1)
  }, [])

  return { ...snapshot, retry }
}
