import { createContext, useContext } from 'react'
import type { BackendHealthState } from './useBackendHealth.ts'

/**
 * Estado del backend compartido por toda la app (cabecera + Inicio),
 * para que solo haya una petición a /health en curso.
 */
export const BackendHealthContext = createContext<BackendHealthState | null>(null)

export function useSharedBackendHealth(): BackendHealthState {
  const value = useContext(BackendHealthContext)
  if (!value) {
    throw new Error('useSharedBackendHealth debe usarse dentro de <BackendHealthProvider>')
  }
  return value
}
