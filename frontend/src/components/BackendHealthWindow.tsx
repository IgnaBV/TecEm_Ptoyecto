import { RefreshCw } from 'lucide-react'
import { BACKEND_STATUS_META } from '../config/backendStatus.ts'
import { env } from '../config/env.ts'
import { useSharedBackendHealth } from '../hooks/backendHealthContext.ts'
import type { BackendHealthState } from '../hooks/useBackendHealth.ts'
import { AppWindow } from './ui/AppWindow.tsx'
import { Button } from './ui/Button.tsx'
import { StatusIndicator } from './ui/StatusIndicator.tsx'
import { TerminalBlock, type TerminalLine } from './ui/TerminalBlock.tsx'

const timeFormatter = new Intl.DateTimeFormat('es', { hour: '2-digit', minute: '2-digit', second: '2-digit' })

/** Ruta del endpoint tal como se muestra en el comando (`/api/v1/health`). */
function healthPath(): string {
  const full = `${env.apiBaseUrl}/health`
  try {
    return new URL(full).pathname
  } catch {
    return full
  }
}

function Field({ name, value, tone }: { name: string; value: string; tone?: string }) {
  return (
    <>
      <span className="text-fg-muted">{name}: </span>
      <span className={tone ?? 'text-fg'}>{value}</span>
    </>
  )
}

function buildLines({ status, data, error }: BackendHealthState): TerminalLine[] {
  const lines: TerminalLine[] = [{ kind: 'command', command: `curl ${healthPath()}` }]

  if (status === 'loading') {
    lines.push({ kind: 'output', text: 'Conectando con el backend…', tone: 'muted' })
    return lines
  }

  if (status === 'offline' || !data) {
    lines.push({ kind: 'output', text: `curl: ${error ?? 'No se pudo obtener el estado del backend.'}`, tone: 'danger' })
    return lines
  }

  const dbOk = data.database.status === 'ok'
  const serverTime = new Date(data.timestamp)
  lines.push(
    {
      kind: 'output',
      text: <Field name="status" value={data.status} tone={data.status === 'ok' ? 'text-success' : 'text-warning'} />,
    },
    { kind: 'output', text: <Field name="versión" value={data.version} /> },
    { kind: 'output', text: <Field name="entorno" value={data.environment} /> },
    {
      kind: 'output',
      text: (
        <Field
          name="base_de_datos"
          value={`${dbOk ? 'Operativa' : 'Con errores'} (${data.database.engine})`}
          tone={dbOk ? 'text-success' : 'text-warning'}
        />
      ),
    },
    {
      kind: 'output',
      text: (
        <>
          <span className="text-fg-muted">hora_servidor: </span>
          {Number.isNaN(serverTime.getTime()) ? (
            <span>{data.timestamp}</span>
          ) : (
            <time dateTime={data.timestamp}>{timeFormatter.format(serverTime)}</time>
          )}
        </>
      ),
    },
  )
  return lines
}

/** Ventana `health.exe`: muestra los datos reales de GET /health como salida de terminal. */
export function BackendHealthWindow() {
  const health = useSharedBackendHealth()
  const { status, lastChecked, retry } = health
  const meta = BACKEND_STATUS_META[status]
  const loading = status === 'loading'

  return (
    <AppWindow title="health.exe" labelledBy="backend-status-title" bodyClassName="p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="backend-status-title" className="text-base font-semibold text-fg">
          Estado del backend
        </h2>
        <div role="status" aria-live="polite" data-testid="backend-status">
          <StatusIndicator tone={meta.tone} label={meta.label} pulse={loading} />
        </div>
      </div>
      <p className="mt-1 text-sm text-fg-muted">{meta.summary}</p>

      <TerminalBlock className="mt-4" label="Respuesta de GET /health" lines={buildLines(health)} cursor={!loading} />

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="font-mono text-xs text-fg-muted">
          última_comprobación:{' '}
          {lastChecked ? (
            <time className="text-fg" dateTime={lastChecked.toISOString()}>
              {timeFormatter.format(lastChecked)}
            </time>
          ) : (
            '—'
          )}
        </p>
        <Button variant="secondary" onClick={retry} disabled={loading} className="px-3 py-2">
          <RefreshCw aria-hidden="true" className={`size-4 ${loading ? 'animate-spin' : ''}`} />
          Reintentar
        </Button>
      </div>
    </AppWindow>
  )
}
