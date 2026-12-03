import { Ban, Circle, CircleCheck, Lightbulb, LoaderCircle, Timer } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import type { ChallengeAttempt } from '../../types/classroom.ts'
import { TUTOR_LABELS } from './format.ts'

interface ChallengePanelProps {
  attempt: ChallengeAttempt
  validating: boolean
  actionError: string | null
  hintPending: boolean
  onRequestHint: () => void
  onValidate: () => void
  onRequestAbandon: () => void
}

function useRemaining(expiresAt: string | null): number | null {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!expiresAt) return undefined
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [expiresAt])
  if (!expiresAt) return null
  return Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000))
}

const ATTEMPT_LABELS = {
  active: 'En curso',
  completed: 'Completado',
  abandoned: 'Abandonado',
  expired: 'Tiempo agotado',
} as const

/** Panel del reto: instrucciones, objetivos, temporizador, pistas y acciones. */
export function ChallengePanel({
  attempt,
  validating,
  actionError,
  hintPending,
  onRequestHint,
  onValidate,
  onRequestAbandon,
}: ChallengePanelProps) {
  const objectivesId = useId()
  const remaining = useRemaining(attempt.status === 'active' ? attempt.expires_at : null)
  const isActive = attempt.status === 'active'
  const hintsLeft = attempt.hints_total - attempt.hints.length
  const minutes = remaining === null ? null : Math.floor(remaining / 60)
  const seconds = remaining === null ? null : remaining % 60

  return (
    <AppWindow title="reto.exe" bodyClassName="flex flex-col gap-5 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        {attempt.is_preview ? <Badge tone="warning">Vista previa del docente</Badge> : null}
        <Badge tone={isActive ? 'accent' : attempt.status === 'completed' ? 'success' : 'neutral'}>
          {ATTEMPT_LABELS[attempt.status]}
        </Badge>
        <Badge>{`Intento ${attempt.attempt_number}`}</Badge>
        <Badge>{`Tutor: ${TUTOR_LABELS[attempt.tutor].label}`}</Badge>
        {remaining !== null ? (
          <span
            role="timer"
            aria-label="Tiempo restante"
            className={`inline-flex items-center gap-1.5 font-mono text-xs ${remaining < 120 ? 'text-danger' : 'text-fg-muted'}`}
          >
            <Timer aria-hidden="true" className="size-3.5" />
            {`${minutes}:${String(seconds).padStart(2, '0')}`}
          </span>
        ) : null}
      </div>

      {attempt.instructions ? <p className="text-sm text-fg">{attempt.instructions}</p> : null}

      <section aria-labelledby={objectivesId} className="flex flex-col gap-2">
        <h2 id={objectivesId} className="font-mono text-xs tracking-wider text-fg-muted uppercase">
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

      {validating ? (
        <p role="status" className="flex items-center gap-2 text-sm text-fg-muted">
          <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
          Comprobando objetivos…
        </p>
      ) : null}

      {attempt.hints_total > 0 ? (
        <section aria-label="Pistas" className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="secondary"
              size="sm"
              onClick={onRequestHint}
              disabled={!isActive || hintPending || hintsLeft <= 0}
            >
              <Lightbulb aria-hidden="true" className="size-3.5" />
              {hintPending ? 'Pidiendo pista…' : 'Pedir pista'}
            </Button>
            <span className="font-mono text-xs text-fg-muted">
              Pistas {attempt.hints.length}/{attempt.hints_total}
            </span>
          </div>
          {attempt.autonomy_bonus_pct > 0 ? (
            <p className="text-xs text-fg-muted">
              Bono de autonomía: +{attempt.autonomy_bonus_pct} % si lo completas sin pistas ni tutor. Tus puntos base no
              cambian.
            </p>
          ) : null}
          {attempt.hints.length > 0 ? (
            <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-sm text-fg">
              {attempt.hints.map((hint) => (
                <li key={hint}>{hint}</li>
              ))}
            </ol>
          ) : null}
        </section>
      ) : null}

      {actionError ? (
        <p role="alert" className="text-sm text-danger">
          {actionError}
        </p>
      ) : null}

      {isActive ? (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={onValidate} disabled={validating}>
            <CircleCheck aria-hidden="true" className="size-3.5" />
            Comprobar
          </Button>
          <Button variant="danger" size="sm" onClick={onRequestAbandon}>
            <Ban aria-hidden="true" className="size-3.5" />
            Abandonar
          </Button>
        </div>
      ) : null}
    </AppWindow>
  )
}
