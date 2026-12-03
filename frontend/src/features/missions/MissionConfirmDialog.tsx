import type { LucideIcon } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { LabDialog } from '../lab/LabDialog.tsx'

interface MissionConfirmDialogProps {
  open: boolean
  title: string
  description: ReactNode
  confirmLabel: string
  pendingLabel: string
  icon: LucideIcon
  pending: boolean
  error: string | null
  /** Etiqueta del botón que cierra sin confirmar (por defecto "Cancelar"). */
  cancelLabel?: string
  onCancel: () => void
  /** Solo se llama tras la confirmación explícita del usuario. */
  onConfirm: () => void
}

/** Confirmación antes de reiniciar o abandonar un intento de misión, o de pedir una pista con ayuda. */
export function MissionConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  pendingLabel,
  icon: Icon,
  pending,
  error,
  cancelLabel = 'Cancelar',
  onCancel,
  onConfirm,
}: MissionConfirmDialogProps) {
  const descriptionId = useId()
  const close = () => {
    if (!pending) onCancel()
  }

  return (
    <LabDialog
      open={open}
      title={title}
      process="mision.exe"
      onClose={close}
      describedBy={descriptionId}
      className="sm:max-w-md"
      footer={
        <>
          <Button data-autofocus variant="secondary" onClick={close} disabled={pending}>
            {cancelLabel}
          </Button>
          <Button onClick={onConfirm} disabled={pending}>
            <Icon aria-hidden="true" className="size-4" />
            {pending ? pendingLabel : confirmLabel}
          </Button>
        </>
      }
    >
      <div id={descriptionId} className="mt-2 text-sm leading-relaxed text-fg-muted">
        {description}
      </div>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      ) : null}
    </LabDialog>
  )
}
