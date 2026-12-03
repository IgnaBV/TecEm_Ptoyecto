import { CalendarClock, Eye, Gauge, Pencil, Play, RotateCcw, Send, Archive, Timer, Trophy } from 'lucide-react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import type { ChallengeCard, ClassRole } from '../../types/classroom.ts'
import { AVAILABILITY_LABELS, DIFFICULTY_LABELS, STATE_LABELS, STATUS_LABELS, formatDateTime } from './format.ts'

interface ChallengeCardViewProps {
  challenge: ChallengeCard
  role: ClassRole
  busy: boolean
  editTo?: string
  onStart: () => void
  onPreview?: () => void
  onPublish?: () => void
  onArchive?: () => void
}

/** Tarjeta de reto: vista del estudiante (estado y acción) o del docente (borrador, publicar, probar). */
export function ChallengeCardView({
  challenge,
  role,
  busy,
  editTo,
  onStart,
  onPreview,
  onPublish,
  onArchive,
}: ChallengeCardViewProps) {
  const availability = AVAILABILITY_LABELS[challenge.availability]
  const teacher = role === 'teacher'
  const state = challenge.my_state ? STATE_LABELS[challenge.my_state] : null
  const status = STATUS_LABELS[challenge.status] ?? { label: challenge.status, tone: 'neutral' as const }
  const canPlay = challenge.availability === 'open' && challenge.my_state !== 'failed'
  const playLabel =
    challenge.my_state === 'active' ? 'Continuar' : challenge.my_state === 'completed' ? 'Practicar de nuevo' : 'Empezar'
  const PlayIcon = challenge.my_state === 'completed' ? RotateCcw : Play

  return (
    <AppWindow
      as="article"
      title={`reto-${challenge.id.slice(0, 6)}`}
      interactive
      className="flex h-full flex-col"
      bodyClassName="flex flex-1 flex-col gap-3 p-5"
    >
      <div className="flex flex-wrap items-center gap-2">
        {teacher ? <Badge tone={status.tone}>{status.label}</Badge> : null}
        {teacher && challenge.has_unpublished_changes && challenge.published_version !== null ? (
          <Badge tone="warning">Cambios sin publicar</Badge>
        ) : null}
        {state ? <Badge tone={state.tone}>{state.label}</Badge> : null}
        {challenge.status === 'published' ? <Badge tone={availability.tone}>{availability.label}</Badge> : null}
      </div>
      <h3 className="text-base font-semibold text-fg">{challenge.title}</h3>
      {challenge.description ? <p className="line-clamp-3 text-sm text-fg-muted">{challenge.description}</p> : null}
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 font-mono text-xs text-fg-muted">
        <div className="flex items-center gap-1.5">
          <Gauge aria-hidden="true" className="size-3.5" />
          <dt className="sr-only">Dificultad</dt>
          <dd>{DIFFICULTY_LABELS[challenge.difficulty] ?? challenge.difficulty}</dd>
        </div>
        <div className="flex items-center gap-1.5">
          <Trophy aria-hidden="true" className="size-3.5" />
          <dt className="sr-only">Puntos</dt>
          <dd>
            {!teacher && challenge.my_points ? `${challenge.my_points}/` : ''}
            {challenge.base_points} pts
          </dd>
        </div>
        {challenge.due_at ? (
          <div className="col-span-2 flex items-center gap-1.5">
            <CalendarClock aria-hidden="true" className="size-3.5" />
            <dt className="sr-only">Fecha límite</dt>
            <dd>Hasta {formatDateTime(challenge.due_at)}</dd>
          </div>
        ) : null}
        {challenge.time_limit_minutes ? (
          <div className="flex items-center gap-1.5">
            <Timer aria-hidden="true" className="size-3.5" />
            <dt className="sr-only">Tiempo</dt>
            <dd>{challenge.time_limit_minutes} min</dd>
          </div>
        ) : null}
        {challenge.max_attempts ? (
          <div className="flex items-center gap-1.5">
            <dt className="sr-only">Intentos</dt>
            <dd>
              {!teacher ? `${challenge.attempts_used ?? 0}/` : ''}
              {challenge.max_attempts} intentos
            </dd>
          </div>
        ) : null}
      </dl>
      <div className="mt-auto flex flex-wrap gap-2 pt-2">
        {teacher ? (
          <>
            {editTo && challenge.status !== 'archived' ? (
              <Button variant="secondary" size="sm" to={editTo}>
                <Pencil aria-hidden="true" className="size-3.5" />
                Editar
              </Button>
            ) : null}
            {onPreview ? (
              <Button variant="secondary" size="sm" onClick={onPreview} disabled={busy}>
                <Eye aria-hidden="true" className="size-3.5" />
                Probar
              </Button>
            ) : null}
            {onPublish && challenge.status !== 'archived' && challenge.has_unpublished_changes ? (
              <Button size="sm" onClick={onPublish} disabled={busy}>
                <Send aria-hidden="true" className="size-3.5" />
                Publicar v{challenge.version}
              </Button>
            ) : null}
            {onArchive && challenge.status === 'published' ? (
              <Button variant="ghost" size="sm" onClick={onArchive} disabled={busy}>
                <Archive aria-hidden="true" className="size-3.5" />
                Archivar
              </Button>
            ) : null}
          </>
        ) : (
          <Button size="sm" onClick={onStart} disabled={busy || !canPlay}>
            <PlayIcon aria-hidden="true" className="size-3.5" />
            {playLabel}
          </Button>
        )}
      </div>
    </AppWindow>
  )
}
