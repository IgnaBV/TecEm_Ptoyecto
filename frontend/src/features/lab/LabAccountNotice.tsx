import { X } from 'lucide-react'
import { Button } from '../../components/ui/Button.tsx'
import type { LabLinkPrompt } from '../../hooks/useLabSession.ts'
import { LabDialog } from './LabDialog.tsx'

interface LabAccountNoticeProps {
  prompt: LabLinkPrompt
  error: string | null
  linking: boolean
  onLink: () => void
  onStartPersonal: () => void
  onDismiss: () => void
}

/** Aviso para vincular el laboratorio de invitado a la cuenta (contrato §8). */
export function LabAccountNotice({ prompt, error, linking, onLink, onStartPersonal, onDismiss }: LabAccountNoticeProps) {
  if (prompt === null && error === null) return null
  const choosing = prompt === 'choose'
  return (
    <div
      role="status"
      className="flex flex-col gap-3 rounded-md border border-accent/40 bg-accent-soft px-4 py-3 text-sm text-fg"
    >
      {prompt === 'choose' ? (
        <p>Tienes un laboratorio de invitado. Puedes vincularlo a tu cuenta o empezar un laboratorio personal nuevo.</p>
      ) : prompt === 'offer' ? (
        <p>Tienes también un laboratorio de invitado guardado en este navegador. Puedes vincularlo a tu cuenta.</p>
      ) : null}
      {error ? <p className="text-danger">{error}</p> : null}
      {prompt !== null ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={onLink} disabled={linking} className="px-3 py-2 text-xs">
            Vincular este laboratorio a mi cuenta
          </Button>
          {choosing ? (
            <Button variant="secondary" onClick={onStartPersonal} disabled={linking} className="px-3 py-2 text-xs">
              Empezar un laboratorio personal nuevo
            </Button>
          ) : (
            <Button variant="secondary" onClick={onDismiss} className="px-3 py-2 text-xs">
              Ahora no
            </Button>
          )}
        </div>
      ) : (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Cerrar aviso"
          className="self-start rounded-sm p-0.5 text-fg-muted hover:text-fg"
        >
          <X aria-hidden="true" className="size-4" />
        </button>
      )}
    </div>
  )
}

interface LabConflictDialogProps {
  open: boolean
  linking: boolean
  onKeep: () => void
  onReplace: () => void
}

/** 409 `personal_lab_exists`: elegir qué laboratorio personal se conserva. */
export function LabConflictDialog({ open, linking, onKeep, onReplace }: LabConflictDialogProps) {
  return (
    <LabDialog
      open={open}
      title="Ya tienes un laboratorio personal"
      process="vincular_laboratorio.exe"
      onClose={onKeep}
      footer={
        <>
          <Button variant="secondary" onClick={onKeep} className="px-3 py-2 text-xs">
            Mantener mi laboratorio personal
          </Button>
          <Button onClick={onReplace} disabled={linking} className="px-3 py-2 text-xs">
            Usar este laboratorio y archivar el anterior
          </Button>
        </>
      }
    >
      <p className="mt-2 text-sm text-fg-muted">
        Solo puede haber un laboratorio personal activo. El anterior se archivará y se conservará en la base de datos.
        Si mantienes tu laboratorio personal, el de invitado no cambia.
      </p>
    </LabDialog>
  )
}
