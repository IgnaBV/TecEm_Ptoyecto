import { useId } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { LabDialog } from '../lab/LabDialog.tsx'
import { toSingleLine } from '../lab/sanitize.ts'

interface ReplaceLineDialogProps {
  /** Comando que se quiere insertar; `null` = diálogo cerrado. */
  command: string | null
  /** Lo que el usuario tiene escrito ahora en la terminal. */
  currentLine: string
  onCancel: () => void
  onConfirm: () => void
}

/** Confirmación antes de sustituir una línea que el usuario está escribiendo. */
export function ReplaceLineDialog({ command, currentLine, onCancel, onConfirm }: ReplaceLineDialogProps) {
  const descriptionId = useId()
  return (
    <LabDialog
      open={command !== null}
      title="¿Reemplazar la línea actual?"
      process="tutor.exe"
      onClose={onCancel}
      describedBy={descriptionId}
      className="sm:max-w-md"
      footer={
        <>
          <Button data-autofocus variant="secondary" onClick={onCancel}>
            Cancelar
          </Button>
          <Button onClick={onConfirm}>Reemplazar</Button>
        </>
      }
    >
      <div id={descriptionId} className="mt-2 flex flex-col gap-2 text-sm leading-relaxed text-fg-muted">
        <p>Ya estás escribiendo algo en la terminal. Si continúas, se sustituirá por el comando del tutor (no se ejecutará).</p>
        <p>
          Ahora: <code className="break-all font-mono text-fg">{toSingleLine(currentLine)}</code>
        </p>
        <p>
          Nuevo: <code className="break-all font-mono text-fg">{toSingleLine(command ?? '')}</code>
        </p>
      </div>
    </LabDialog>
  )
}
