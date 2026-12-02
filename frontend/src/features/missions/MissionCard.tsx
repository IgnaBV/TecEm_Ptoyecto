import { useId } from 'react'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { ROUTES } from '../../config/navigation.ts'
import { loginPathFor } from '../../auth/nextPath.ts'
import type { MissionSummary } from '../../types/missions.ts'
import { MISSION_ACTION_LABEL, MISSION_STATUS_META } from './missionStatus.ts'

interface MissionCardProps {
  mission: MissionSummary
  /** `false` para invitados: no hay estado y la acción lleva al acceso. */
  authenticated: boolean
  starting: boolean
  onStart: (mission: MissionSummary) => void
}

/** Misión del catálogo: estado con icono y texto, prerrequisitos y acción. */
export function MissionCard({ mission, authenticated, starting, onStart }: MissionCardProps) {
  const titleId = useId()
  const status = mission.status
  const meta = status ? MISSION_STATUS_META[status] : null
  const StatusIcon = meta?.icon
  const pending = mission.prerequisites.filter((prerequisite) => prerequisite.completed !== true)
  const actionLabel = status ? MISSION_ACTION_LABEL[status] : 'Iniciar'

  return (
    <article
      aria-labelledby={titleId}
      data-status={status ?? 'guest'}
      className={`flex flex-col gap-4 rounded-md border bg-surface-raised p-4 sm:flex-row sm:items-start sm:justify-between sm:p-5 ${
        status === 'locked' ? 'border-line/60 opacity-80' : 'border-line'
      }`}
    >
      <div className="flex min-w-0 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {meta && StatusIcon ? (
            <span className="inline-flex items-center gap-1.5 font-mono text-xs text-fg-muted">
              <StatusIcon aria-hidden="true" className="size-3.5" />
              {meta.label}
            </span>
          ) : null}
          <Badge>{mission.difficulty_label}</Badge>
          <Badge tone="accent">{`${mission.xp_reward} XP`}</Badge>
        </div>

        <h3 id={titleId} className="text-lg font-semibold text-fg">
          {mission.title}
        </h3>
        <p className="text-sm text-fg-muted">{mission.summary}</p>

        <ul aria-label="Comandos relacionados" className="flex flex-wrap gap-1.5">
          {mission.commands.map((command) => (
            <li key={command}>
              <code className="rounded-sm border border-line bg-surface-sunken px-1.5 py-0.5 font-mono text-xs text-fg">
                {command}
              </code>
            </li>
          ))}
        </ul>

        <p className="font-mono text-xs text-fg-muted">{`${mission.objectives_total} objetivos`}</p>

        {status === 'locked' ? (
          <p className="text-sm text-fg-muted">
            <span className="text-fg">Completa antes: </span>
            {(pending.length > 0 ? pending : mission.prerequisites).map((prerequisite) => prerequisite.title).join(', ')}
          </p>
        ) : null}
      </div>

      <div className="shrink-0">
        {!authenticated ? (
          <Button to={loginPathFor(ROUTES.misiones)} variant="secondary" className="px-3 py-2">
            Iniciar
          </Button>
        ) : actionLabel !== null ? (
          <Button
            variant={status === 'in_progress' ? 'primary' : 'secondary'}
            onClick={() => onStart(mission)}
            disabled={starting}
            className="px-3 py-2"
          >
            {starting ? 'Abriendo…' : actionLabel}
          </Button>
        ) : null}
      </div>
    </article>
  )
}
