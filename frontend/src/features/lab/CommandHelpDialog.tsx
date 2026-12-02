import { Button } from '../../components/ui/Button.tsx'
import type { LabCommandsStatus } from '../../hooks/useLabSession.ts'
import type { LabCommandInfo } from '../../types/lab.ts'
import { LabDialog } from './LabDialog.tsx'

interface CommandHelpDialogProps {
  open: boolean
  onClose: () => void
  commands: readonly LabCommandInfo[] | null
  status: LabCommandsStatus
  onRetry: () => void
}

/** Ayuda con los comandos disponibles (GET /lab/commands). */
export function CommandHelpDialog({ open, onClose, commands, status, onRetry }: CommandHelpDialogProps) {
  return (
    <LabDialog open={open} title="Comandos disponibles" process="help.exe" onClose={onClose} className="sm:max-w-2xl">
      <p className="mt-1 text-sm text-fg-muted">
        Escríbelos en la terminal. También puedes usar <code className="font-mono text-fg">help COMANDO</code> para ver
        la ayuda detallada de uno.
      </p>

      {status === 'error' ? (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <p role="alert" className="text-sm text-danger">
            No se pudo cargar la lista de comandos.
          </p>
          <Button variant="secondary" onClick={onRetry} className="px-3 py-1.5 text-xs">
            Reintentar
          </Button>
        </div>
      ) : null}

      {status !== 'error' && !commands ? (
        <p role="status" className="mt-4 font-mono text-xs text-fg-muted">
          Cargando comandos…
        </p>
      ) : null}

      {commands ? (
        <ul className="mt-4 flex flex-col divide-y divide-line" aria-label="Lista de comandos">
          {commands.map((command) => (
            <li key={command.name} className="py-3 first:pt-0 last:pb-0">
              <h3 className="font-mono text-sm font-semibold text-accent">{command.name}</h3>
              <p className="mt-1 text-sm text-fg">{command.summary}</p>
              <p className="mt-1.5 font-mono text-xs text-fg-muted">
                uso: <code className="text-fg">{command.usage}</code>
              </p>
              {command.examples.length > 0 ? (
                <ul className="mt-1.5 flex flex-wrap gap-1.5" aria-label={`Ejemplos de ${command.name}`}>
                  {command.examples.map((example) => (
                    <li key={example}>
                      <code className="rounded-sm border border-line bg-surface-sunken px-1.5 py-0.5 font-mono text-xs text-fg">
                        {example}
                      </code>
                    </li>
                  ))}
                </ul>
              ) : null}
              {command.notes.length > 0 ? (
                <ul className="mt-1.5 list-disc pl-5 text-xs text-fg-muted">
                  {command.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </LabDialog>
  )
}
