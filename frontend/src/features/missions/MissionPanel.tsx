import { Ban, Lightbulb, LoaderCircle, RotateCcw, CircleCheck, Circle } from 'lucide-react'
import { useId } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import type { MissionValidationStatus } from '../../hooks/useMissionAttempt.ts'
import type { AttemptView } from '../../types/missions.ts'
import { ATTEMPT_STATUS_META } from './missionStatus.ts'

interface MissionPanelProps {
  attempt: AttemptView
  validation: MissionValidationStatus
  validationError: string | null
  onRetryValidation: () => void
  actionError: string | null
  hintPending: boolean
  onRequestHint: () => void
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
  onRequestRestart,
  onRequestAbandon,
}: MissionPanelProps) {
  const objectivesHeadingId = useId()
  const isActive = attempt.status === 'active'
  const hintsLeft = attempt.hints_total - attempt.hints_revealed.length
  const hintsExhausted = hintsLeft <= 0
  const statusMeta = ATTEMPT_STATUS_META[attempt.status]
  const StatusIcon = statusMeta.icon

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
            onClick={onRequestHint}
            disabled={!isActive || hintPending || hintsExhausted}
            className="px-3 py-1.5 text-xs"
          >
            <Lightbulb aria-hidden="true" className="size-3.5" />
            {hintPending ? 'Pidiendo pista…' : 'Pedir pista'}
          </Button>
          <span className="font-mono text-xs text-fg-muted">
            Pistas {attempt.hints_revealed.length}/{attempt.hints_total}
          </span>
        </div>
        {attempt.hints_revealed.length > 0 ? (
          <ol className="flex flex-col gap-1.5 text-sm text-fg">
            {attempt.hints_revealed.map((hint) => (
              <li key={hint.level} className="flex gap-2">
                <span className="font-mono text-xs text-accent">{`Pista ${hint.level}:`}</span>
                <span>{hint.text}</span>
              </li>
            ))}
          </ol>
        ) : null}
      </section>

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
    </AppWindow>
  )
}
