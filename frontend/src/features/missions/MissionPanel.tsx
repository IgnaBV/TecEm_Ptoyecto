import { Ban, Lightbulb, LoaderCircle, RotateCcw, CircleCheck, Circle } from 'lucide-react'
import { useId, useState } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import type { MissionValidationStatus } from '../../hooks/useMissionAttempt.ts'
import type { AttemptView } from '../../types/missions.ts'
import { hintLabelText } from '../tutor/tutorLabels.ts'
import { ATTEMPT_STATUS_META } from './missionStatus.ts'
import { MissionConfirmDialog } from './MissionConfirmDialog.tsx'

/** Texto fijo de la bonificación por autonomía (contrato Fase 6.1 §7). */
const AUTONOMY_EXPLANATION =
  'La consigues si completas la misión por primera vez sin pistas ni ayuda del tutor sobre la misión y sin superar el límite de errores. Preguntar qué hace un comando no cuenta.'

/** Confirmación antes de la primera pista con ayuda (contrato Fase 6.1 §5). */
const HINT_CONFIRMATION_TITLE = '¿Quieres ayuda con la misión?'
const HINT_CONFIRMATION_MESSAGE =
  'Esta ayuda te orientará directamente sobre la misión. Si decides recibirla, dejarás de ser elegible para la bonificación por autonomía del 5 %. Tu XP base y las demás bonificaciones no se verán afectadas.'

type AutonomyView = AttemptView['autonomy']

/** Texto y tono del estado de autonomía (contrato Fase 6.1 §7). El backend decide el estado. */
function autonomyStateText(autonomy: AutonomyView): { text: string; tone: string } {
  switch (autonomy.state) {
    case 'available':
      return { text: 'Disponible: aún no hay órdenes para evaluar.', tone: 'text-fg' }
    case 'in_progress':
      return {
        text: `En progreso: ${autonomy.errors} de ${autonomy.error_budget} errores permitidos. Se confirma al completar la misión.`,
        tone: 'text-fg',
      }
    case 'too_many_errors':
      return {
        text: `Precisión insuficiente: ${autonomy.errors} errores (máximo ${autonomy.error_budget}). Tu XP base no cambia.`,
        tone: 'text-warning',
      }
    case 'assisted':
      return {
        text: 'Asistencia utilizada en esta misión. Puedes seguir aprendiendo y obtener toda la experiencia base.',
        tone: 'text-warning',
      }
    case 'unavailable':
      return { text: 'No disponible con la política de recompensas actual.', tone: 'text-fg-muted' }
    case 'earned':
      return { text: 'Obtenida al completar la misión.', tone: 'text-success' }
    case 'not_earned':
      return { text: 'No obtenida en esta misión.', tone: 'text-fg-muted' }
    case 'replay':
      return { text: '', tone: 'text-fg-muted' }
  }
}

interface MissionPanelProps {
  attempt: AttemptView
  validation: MissionValidationStatus
  validationError: string | null
  onRetryValidation: () => void
  actionError: string | null
  hintPending: boolean
  /** Pide la siguiente pista; `acceptAssistance` = el estudiante ha confirmado la ayuda sobre la misión. */
  onRequestHint: (acceptAssistance: boolean) => void
  /** El backend ha pedido confirmar la ayuda antes de dar la pista (409). */
  hintConfirmationRequired: boolean
  onDismissHintConfirmation: () => void
  onRequestRestart: () => void
  onRequestAbandon: () => void
}

/**
 * Panel de la misión en curso: objetivos, XP disponible, pistas y controles del intento.
 * Todo lo que muestra viene del backend; aquí no se calcula nada de la recompensa.
 */
export function MissionPanel({
  attempt,
  validation,
  validationError,
  onRetryValidation,
  actionError,
  hintPending,
  onRequestHint,
  hintConfirmationRequired,
  onDismissHintConfirmation,
  onRequestRestart,
  onRequestAbandon,
}: MissionPanelProps) {
  const objectivesHeadingId = useId()
  const [hintDialogOpen, setHintDialogOpen] = useState(false)
  const isActive = attempt.status === 'active'
  const hintsLeft = attempt.hints_total - attempt.hints_revealed.length
  const hintsExhausted = hintsLeft <= 0
  const statusMeta = ATTEMPT_STATUS_META[attempt.status]
  const StatusIcon = statusMeta.icon
  const autonomy = attempt.autonomy
  const autonomyPct = Math.round(autonomy.bonus_pct * 100)
  const autonomyState = autonomyStateText(autonomy)
  // En repeticiones no hay XP, así que tampoco hay bonificación que perder.
  const showAutonomy = autonomy.state !== 'replay'
  // La primera pista con ayuda sobre la misión pide confirmación antes de revelarse.
  const askBeforeHint = autonomy.eligible && !attempt.is_replay && !hintsExhausted
  const autonomyHeadingId = useId()

  const requestHintClick = () => {
    if (askBeforeHint) setHintDialogOpen(true)
    else onRequestHint(false)
  }

  const acceptHint = () => {
    setHintDialogOpen(false)
    onDismissHintConfirmation()
    onRequestHint(true)
  }

  const declineHint = () => {
    setHintDialogOpen(false)
    onDismissHintConfirmation()
  }

  return (
    <AppWindow title="mision.exe" className="flex flex-col" bodyClassName="flex flex-col gap-5 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="accent">{`Capítulo ${attempt.mission.chapter}`}</Badge>
        <Badge>{attempt.mission.difficulty_label}</Badge>
        <Badge>{attempt.is_replay ? 'Repetición: sin XP' : `XP disponible: ${attempt.mission.xp_reward}`}</Badge>
        <Badge>{`Intento ${attempt.attempt_number}`}</Badge>
        <span className="inline-flex items-center gap-1.5 font-mono text-xs text-fg-muted">
          <StatusIcon aria-hidden="true" className="size-3.5" />
          {statusMeta.label}
        </span>
      </div>

      <section aria-labelledby={objectivesHeadingId} className="flex flex-col gap-2">
        <h2 id={objectivesHeadingId} className="font-mono text-xs tracking-wider text-fg-muted uppercase">
          Objetivos {attempt.objectives_completed}/{attempt.objectives_total}
        </h2>
        <ul className="flex flex-col gap-2">
          {attempt.objectives.map((objective) => {
            const Icon = objective.completed ? CircleCheck : Circle
            return (
              <li key={objective.key} className="flex items-start gap-2.5 text-sm">
                <Icon
                  aria-hidden="true"
                  className={`mt-0.5 size-4 shrink-0 ${objective.completed ? 'text-success' : 'text-fg-muted'}`}
                />
                <span className={objective.completed ? 'text-fg' : 'text-fg-muted'}>{objective.description}</span>
                <span className="sr-only">{objective.completed ? '(completado)' : '(pendiente)'}</span>
              </li>
            )
          })}
        </ul>
      </section>

      {validation === 'checking' ? (
        <p role="status" className="flex items-center gap-2 text-sm text-fg-muted">
          <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
          Comprobando objetivos…
        </p>
      ) : null}
      {validation === 'error' ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-danger">
          <p>{validationError ?? 'No se pudo comprobar la misión.'}</p>
          <Button variant="secondary" onClick={onRetryValidation} className="px-3 py-1.5 text-xs">
            Reintentar comprobación
          </Button>
        </div>
      ) : null}

      <section aria-label="Pistas" className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            onClick={requestHintClick}
            disabled={!isActive || hintPending || hintsExhausted}
            className="px-3 py-1.5 text-xs"
          >
            <Lightbulb aria-hidden="true" className="size-3.5" />
            {hintPending ? 'Pidiendo pista…' : 'Pedir pista'}
          </Button>
          <span className="font-mono text-xs text-fg-muted">
            Pistas {attempt.hints_revealed.length}/{attempt.hints_total}
          </span>
          {showAutonomy && autonomy.eligible ? (
            <span className="text-xs text-fg-muted">Usar una pista hace perder la bonificación por autonomía.</span>
          ) : null}
        </div>
        {attempt.hints_revealed.length > 0 ? (
          <>
            <ol className="flex flex-col gap-1.5 text-sm text-fg">
              {attempt.hints_revealed.map((hint) => (
                <li key={hint.level} className="flex flex-col gap-0.5">
                  <span className="font-mono text-xs text-accent">{hintLabelText(hint.level)}</span>
                  <span>{hint.text}</span>
                </li>
              ))}
            </ol>
            <p className="text-xs text-fg-muted">Tu XP base no cambia.</p>
          </>
        ) : null}
      </section>

      {showAutonomy ? (
        <section aria-labelledby={autonomyHeadingId} className="flex flex-col gap-2 border-t border-line pt-4">
          <h2 id={autonomyHeadingId} className="font-mono text-xs tracking-wider text-fg-muted uppercase">
            {`Bonificación por autonomía (+${autonomyPct} %)`}
          </h2>
          <p className="text-sm text-fg-muted">{AUTONOMY_EXPLANATION}</p>
          <p className={`text-sm font-medium ${autonomyState.tone}`}>{autonomyState.text}</p>
        </section>
      ) : null}

      {actionError ? (
        <p role="alert" className="text-sm text-danger">
          {actionError}
        </p>
      ) : null}

      {isActive ? (
        <div className="flex flex-wrap gap-2 border-t border-line pt-4">
          <Button variant="secondary" onClick={onRequestRestart} className="px-3 py-2">
            <RotateCcw aria-hidden="true" className="size-4" />
            Reiniciar misión
          </Button>
          <Button variant="secondary" onClick={onRequestAbandon} className="px-3 py-2">
            <Ban aria-hidden="true" className="size-4" />
            Abandonar
          </Button>
        </div>
      ) : null}

      <MissionConfirmDialog
        open={hintDialogOpen || hintConfirmationRequired}
        title={HINT_CONFIRMATION_TITLE}
        icon={Lightbulb}
        confirmLabel="Recibir ayuda"
        cancelLabel="Continuar por mi cuenta"
        pendingLabel="Pidiendo pista…"
        description={HINT_CONFIRMATION_MESSAGE}
        pending={hintPending}
        error={null}
        onCancel={declineHint}
        onConfirm={acceptHint}
      />
    </AppWindow>
  )
}
