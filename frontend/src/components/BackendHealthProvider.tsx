import type { ReactNode } from 'react'
import { BackendHealthContext } from '../hooks/backendHealthContext.ts'
import { useBackendHealth } from '../hooks/useBackendHealth.ts'

/** Ejecuta una única comprobación de /health y la comparte con sus descendientes. */
export function BackendHealthProvider({ children }: { children: ReactNode }) {
  const health = useBackendHealth()
  return <BackendHealthContext value={health}>{children}</BackendHealthContext>
}
