import { RefreshCw, ShieldCheck } from 'lucide-react'
import { Button } from '../../components/ui/Button.tsx'
import { StatusIndicator, type StatusTone } from '../../components/ui/StatusIndicator.tsx'
import type { LabConnection } from '../../hooks/useLabSession.ts'

export const SAFE_ENVIRONMENT_NOTICE =
  'Entorno virtual seguro: los comandos se simulan y nunca se ejecutan en tu equipo ni en el servidor.'

const CONNECTION_META: Record<LabConnection, { label: string; tone: StatusTone }> = {
  connecting: { label: 'Conectando…', tone: 'neutral' },
  online: { label: 'En línea', tone: 'success' },
  offline: { label: 'Sin conexión', tone: 'danger' },
}

interface LabInfoPanelProps {
  currentDirectory: string | null
  connection: LabConnection
  error: string | null
  /** El laboratorio activo es el personal de la cuenta (si no, es de invitado). */
  personal: boolean
  /** Etiqueta del tipo de entorno; por defecto, según `personal`. */
  kindLabel?: string
  onRetry: () => void
}

/** Directorio actual, tipo de laboratorio, estado de la conexión y aviso de entorno seguro. */
export function LabInfoPanel({
  currentDirectory,
  connection,
  error,
  personal,
  kindLabel,
  onRetry,
}: LabInfoPanelProps) {
  const meta = CONNECTION_META[connection]
  return (
    <div className="flex flex-col gap-3">
      <dl className="flex flex-wrap items-center gap-x-6 gap-y-2 font-mono text-xs">
        <div className="flex min-w-0 items-center gap-2">
          <dt className="text-fg-muted">directorio_actual:</dt>
          <dd className="min-w-0 truncate text-accent" data-testid="lab-cwd" title={currentDirectory ?? undefined}>
            {currentDirectory ?? '—'}
          </dd>
        </div>
        <div className="flex items-center gap-2">
          <dt className="text-fg-muted">laboratorio:</dt>
          <dd data-testid="lab-kind">{kindLabel ?? (personal ? 'Laboratorio personal' : 'Invitado')}</dd>
        </div>
        <div className="flex items-center gap-2">
          <dt className="text-fg-muted">conexión:</dt>
          <dd role="status" aria-live="polite" data-testid="lab-connection">
            <StatusIndicator tone={meta.tone} label={meta.label} pulse={connection === 'connecting'} />
          </dd>
        </div>
      </dl>
      {connection === 'offline' ? (
        <div>
          <Button variant="secondary" onClick={onRetry} className="px-3 py-1.5 text-xs">
            <RefreshCw aria-hidden="true" className="size-3.5" />
            Reintentar conexión
          </Button>
        </div>
      ) : null}
      {connection === 'offline' && error ? <p className="text-sm text-danger">{error}</p> : null}
      <p className="flex items-start gap-2 text-sm text-fg-muted">
        <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-success" />
        <span>{SAFE_ENVIRONMENT_NOTICE}</span>
      </p>
    </div>
  )
}
