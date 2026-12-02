import { CirclePlay, Ban } from 'lucide-react'
import { useId } from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { LabDialog } from '../lab/LabDialog.tsx'

interface ActiveAttemptDialogProps {
  /** Misión que el usuario quiere empezar; `null` = diálogo cerrado. */
  requestedTitle: string | null
  pending: boolean
  error: string | null
  onContinue: () => void
  onSwitch: () => void
  onCancel: () => void
}

/** 409 `active_attempt_exists`: solo se puede tener una misión activa a la vez. */
export function ActiveAttemptDialog({
  requestedTitle,
  pending,
  error,
  onContinue,
  onSwitch,
  onCancel,
}: ActiveAttemptDialogProps) {
  const descriptionId = useId()
  const close = () => {
    if (!pending) onCancel()
  }

  return (
    <LabDialog
      open={requestedTitle !== null}
      title="Ya tienes una misión en curso"
      process="misiones.exe"
      onClose={close}
      describedBy={descriptionId}
      className="sm:max-w-md"
      footer={
        <>
          <Button data-autofocus onClick={onContinue} disabled={pending}>
            <CirclePlay aria-hidden="true" className="size-4" />
            Continuar la misión activa
          </Button>
          <Button variant="secondary" onClick={onSwitch} disabled={pending}>
            <Ban aria-hidden="true" className="size-4" />
            {pending ? 'Abandonando…' : 'Abandonarla y empezar la nueva'}
          </Button>
        </>
      }
    >
      <p id={descriptionId} className="mt-2 text-sm leading-relaxed text-fg-muted">
        Solo puedes tener una misión activa a la vez. Puedes seguir con la que ya empezaste o abandonarla para
        empezar <span className="text-fg">{requestedTitle ?? ''}</span>. Abandonar no da XP.
      </p>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      ) : null}
    </LabDialog>
  )
}
