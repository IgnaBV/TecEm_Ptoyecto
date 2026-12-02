import { RotateCcw } from 'lucide-react'
import { useId, useState } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { describeLabError } from '../../services/labService.ts'
import { LabDialog } from './LabDialog.tsx'

interface ResetConfirmDialogProps {
  open: boolean
  onCancel: () => void
  /** Solo se llama tras la confirmación explícita. */
  onConfirm: () => Promise<void>
}

/** Confirmación explícita antes de reiniciar el entorno del laboratorio. */
export function ResetConfirmDialog({ open, onCancel, onConfirm }: ResetConfirmDialogProps) {
  const descriptionId = useId()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const close = () => {
    if (pending) return
    setError(null)
    onCancel()
  }

  const confirm = async () => {
    setPending(true)
    setError(null)
    try {
      await onConfirm()
    } catch (err) {
      setError(describeLabError(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <LabDialog
      open={open}
      title="¿Reiniciar el entorno?"
      process="reset.exe"
      onClose={close}
      describedBy={descriptionId}
      className="sm:max-w-md"
      footer={
        <>
          <Button data-autofocus variant="secondary" onClick={close} disabled={pending}>
            Cancelar
          </Button>
          <Button onClick={() => void confirm()} disabled={pending}>
            <RotateCcw aria-hidden="true" className="size-4" />
            {pending ? 'Reiniciando…' : 'Sí, reiniciar'}
          </Button>
        </>
      }
    >
      <p id={descriptionId} className="mt-2 text-sm leading-relaxed text-fg-muted">
        Se borrarán los archivos y el historial de este entorno, se recreará la estructura inicial y volverás a{' '}
        <code className="font-mono text-fg">/home/estudiante</code>. Esta acción no se puede deshacer.
      </p>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      ) : null}
    </LabDialog>
  )
}
