import { BrainCircuit, Sparkles } from 'lucide-react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Callout } from '../../components/ui/Callout.tsx'
import { formatRate } from '../missions/format.ts'
import type { AdaptiveBonus, AdaptiveOverview } from '../../types/ranking.ts'

const SOURCE_LABEL: Record<string, string> = {
  model: 'Predicción del modelo Gradient Boosting',
  catalog_prior: 'Sin historial: estimación por la dificultad de la misión',
  none: 'Sin predicción',
}

interface ComponentRow {
  key: string
  label: string
  help: string
  value: number
}

function rows(bonus: AdaptiveBonus): ComponentRow[] {
  return [
    {
      key: 'difficulty',
      label: 'Esfuerzo estimado',
      help:
        bonus.predicted_attempts !== null
          ? `La IA prevé ~${bonus.predicted_attempts.toFixed(1)} intentos para esta misión.`
          : 'Sin predicción disponible.',
      value: bonus.difficulty_pct,
    },
    {
      key: 'catch_up',
      label: 'Impulso por posición',
      help: 'Ayuda a quien va en la mitad baja del ranking (con 3 o más estudiantes).',
      value: bonus.catch_up_pct,
    },
    {
      key: 'performance',
      label: 'Rendimiento',
      help: 'Autonomía: +5 % si completas la misión sin ayuda sobre ella y sin superar el límite de errores.',
      value: bonus.performance_pct,
    },
  ]
}

/** Bonificación adaptativa estimada para la siguiente misión (Fase 7). */
export function AdaptivePanel({ overview }: { overview: AdaptiveOverview }) {
  const preview = overview.preview
  return (
    <AppWindow title="bonificacion_adaptativa.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <BrainCircuit aria-hidden="true" className="size-5 text-accent" />
        <h2 className="text-lg font-semibold text-fg">Gamificación adaptativa</h2>
        <Badge tone={overview.model_available ? 'success' : 'warning'}>
          {overview.model_available ? `modelo v${overview.model_version ?? '?'}` : 'modelo no disponible'}
        </Badge>
        <Badge>{`política v${overview.policy_version}`}</Badge>
      </div>

      {!overview.model_available ? (
        <Callout tone="warning" title="Bonificaciones en pausa">
          El modelo adaptativo no está cargado. Sigues recibiendo la XP base de cada misión.
        </Callout>
      ) : null}

      {overview.next_mission && preview ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-fg-muted">
            Siguiente misión: <span className="font-medium text-fg">{overview.next_mission.title}</span>
            {` · ${overview.next_mission.xp_reward} XP base`}
          </p>
          <div className="flex items-end gap-3">
            <p className="text-4xl font-bold tracking-tight text-accent tabular-nums">{`+${preview.bonus_xp}`}</p>
            <p className="pb-1.5 text-sm text-fg-muted">
              XP extra estimados ({formatRate(preview.total_pct)}; la autonomía puede sumar un 5 % más)
            </p>
          </div>
          <ul className="flex flex-col gap-2.5">
            {rows(preview).map((row) => (
              <li key={row.key} className="flex flex-col gap-1">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-fg">{row.label}</span>
                  <span className="font-mono text-xs text-fg">{`+${formatRate(row.value)}`}</span>
                </div>
                <span className="h-1.5 overflow-hidden rounded-full bg-surface-overlay/70">
                  <span
                    className="block h-full origin-left rounded-full bg-accent [animation:bar-grow_0.8s_ease-out_both]"
                    style={{ width: `${Math.min(100, (row.value / 0.25) * 100)}%` }}
                  />
                </span>
                <span className="text-xs text-fg-muted">{row.help}</span>
              </li>
            ))}
          </ul>
          <p className="font-mono text-[11px] text-fg-muted">{SOURCE_LABEL[preview.source] ?? preview.source}</p>
        </div>
      ) : overview.next_mission === null ? (
        <p className="text-sm text-fg-muted">No quedan misiones disponibles.</p>
      ) : null}

      {overview.history.length > 0 ? (
        <div className="border-t border-line pt-4">
          <p className="flex items-center gap-2 font-mono text-xs text-fg-muted">
            <Sparkles aria-hidden="true" className="size-3.5 text-accent" />
            {`Bonificaciones obtenidas: +${overview.total_bonus_xp} XP`}
          </p>
          <ul className="mt-2 flex flex-col gap-1.5 text-sm">
            {overview.history.slice(0, 5).map((item) => (
              <li key={`${item.mission_id}-${item.created_at}`} className="flex justify-between gap-3">
                <span className="truncate text-fg-muted">{item.mission_title}</span>
                <span className="font-mono text-xs text-fg">
                  {item.bonus.bonus_xp > 0 ? `+${item.bonus.bonus_xp} XP` : 'sin bono'}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </AppWindow>
  )
}
