import { BACKEND_STATUS_META } from '../config/backendStatus.ts'
import { useSharedBackendHealth } from '../hooks/backendHealthContext.ts'
import { StatusIndicator } from './ui/StatusIndicator.tsx'

/**
 * Indicador compacto del estado real del backend para la cabecera.
 * No es región viva: el anuncio lo hace la ventana de Inicio para no duplicarlo.
 */
export function HeaderBackendStatus() {
  const { status, data } = useSharedBackendHealth()
  const meta = BACKEND_STATUS_META[status]
  return (
    <div
      data-testid="header-backend-status"
      className="flex items-center gap-2 rounded-md border border-line bg-surface-raised px-2.5 py-1.5"
      title={data ? `Backend v${data.version} · ${data.environment}` : undefined}
    >
      <span className="hidden font-mono text-xs text-fg-muted sm:inline">backend:</span>
      <span className="sr-only sm:hidden">Backend:</span>
      <StatusIndicator compact tone={meta.tone} label={meta.label} pulse={status === 'loading'} />
    </div>
  )
}
