import { Award, ChartLine, Gauge, Lock, Sparkles, Target, Trophy } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { StatTile } from '../components/ui/StatTile.tsx'
import { AnalyticsSection } from '../features/progress/AnalyticsSection.tsx'
import {
  formatCount,
  formatDateTime,
  formatDuration,
  formatRate,
  NO_VALUE,
} from '../features/missions/format.ts'
import { ATTEMPT_STATUS_META } from '../features/missions/missionStatus.ts'
import { describeMissionError } from '../services/missionsService.ts'
import { getAchievements, getHistory, getProgress } from '../services/progressService.ts'
import type { AchievementItem, AttemptHistoryItem, PerformanceSummary, ProgressOverview } from '../types/progress.ts'

export const HISTORY_PAGE_SIZE = 10

interface ProgressData {
  overview: ProgressOverview
  achievements: AchievementItem[]
  history: AttemptHistoryItem[]
  historyTotal: number
}

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: ProgressData }

/** Progreso del estudiante: nivel, misiones, logros, historial y rendimiento básico. */
export function ProgresoPage() {
  const titleId = useId()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [loadToken, setLoadToken] = useState(0)
  const [loadingMore, setLoadingMore] = useState(false)
  const [moreError, setMoreError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      getProgress(signal),
      getAchievements(signal),
      getHistory({ limit: HISTORY_PAGE_SIZE, offset: 0 }, signal),
    ]).then(
      ([overview, achievements, history]) => {
        if (signal.aborted) return
        setState({
          status: 'ready',
          data: {
            overview,
            achievements: achievements.items,
            history: history.items,
            historyTotal: history.total,
          },
        })
      },
      (err: unknown) => {
        if (signal.aborted) return
        setState({ status: 'error', message: describeMissionError(err) })
      },
    )
    return () => controller.abort()
  }, [loadToken])

  const retry = () => {
    setState({ status: 'loading' })
    setLoadToken((n) => n + 1)
  }

  const loadMore = async () => {
    if (state.status !== 'ready') return
    setLoadingMore(true)
    setMoreError(null)
    try {
      const page = await getHistory({ limit: HISTORY_PAGE_SIZE, offset: state.data.history.length })
      setState((prev) =>
        prev.status === 'ready'
          ? {
              status: 'ready',
              data: {
                ...prev.data,
                history: [...prev.data.history, ...page.items],
                historyTotal: page.total,
              },
            }
          : prev,
      )
    } catch (err) {
      setMoreError(describeMissionError(err))
    } finally {
      setLoadingMore(false)
    }
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <PageHeader
        titleId={titleId}
        kicker="// progreso · tu avance"
        title="Mi progreso"
        description="XP, nivel, misiones y logros. Todo se calcula en el servidor a partir de tus intentos."
        icon={ChartLine}
      />

      {state.status === 'loading' ? (
        <SkeletonRegion label="Cargando tu progreso…" className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[0, 1, 2, 3].map((key) => (
              <SkeletonWindow key={key} lines={1} />
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <SkeletonWindow lines={4} />
            <SkeletonWindow lines={4} />
          </div>
        </SkeletonRegion>
      ) : null}

      {state.status === 'error' ? (
        <Callout
          tone="danger"
          title="No se pudo cargar tu progreso"
          action={
            <Button variant="secondary" size="sm" onClick={retry}>
              Reintentar
            </Button>
          }
        >
          {state.message}
        </Callout>
      ) : null}

      {state.status === 'ready' ? (
        <>
          <DashboardKpis overview={state.data.overview} />
          <AnalyticsSection />
          <div className="grid gap-4 lg:grid-cols-2">
            <LevelPanel overview={state.data.overview} />
            <AchievementsPanel achievements={state.data.achievements} />
          </div>
          <HistoryPanel
            items={state.data.history}
            total={state.data.historyTotal}
            loadingMore={loadingMore}
            moreError={moreError}
            onLoadMore={() => void loadMore()}
          />
          <PerformancePanel summary={state.data.overview.performance} />
        </>
      ) : null}
    </section>
  )
}

function LevelPanel({ overview }: { overview: ProgressOverview }) {
  const { level } = overview
  const percent = Math.round(Math.min(1, Math.max(0, level.progress)) * 100)
  const nextName = level.next_level_title ?? `el nivel ${level.level + 1}`
  const nextText = level.is_max
    ? 'Nivel máximo alcanzado'
    : `Te faltan ${level.xp_to_next ?? NO_VALUE} XP para ${nextName}.`

  return (
    <AppWindow title="nivel.exe" className="flex flex-col" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex flex-col gap-1">
        <p className="font-mono text-xs text-fg-muted">Nivel actual</p>
        <p className="text-2xl font-bold tracking-tight text-fg">{`Nivel ${level.level} · ${level.title}`}</p>
        <p className="font-mono text-sm text-accent">{`XP total: ${overview.xp_total}`}</p>
      </div>

      <div className="flex flex-col gap-2">
        <div
          role="progressbar"
          aria-label="Progreso hacia el siguiente nivel"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-valuetext={level.is_max ? 'Nivel máximo' : `${percent} % hacia el nivel ${level.level + 1}`}
          className="h-2.5 w-full overflow-hidden rounded-full bg-surface-overlay"
        >
          <div className="h-full bg-accent" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-fg-muted">{nextText}</p>
      </div>

      <dl className="grid grid-cols-3 gap-3 border-t border-line pt-4 font-mono text-xs">
        <div>
          <dt className="text-fg-muted">Misiones</dt>
          <dd className="mt-1 text-fg">{`${overview.missions_completed}/${overview.missions_total}`}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">Pendientes</dt>
          <dd className="mt-1 text-fg">{formatCount(overview.missions_pending)}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">Logros</dt>
          <dd className="mt-1 text-fg">{`${overview.achievements_earned}/${overview.achievements_total}`}</dd>
        </div>
      </dl>
    </AppWindow>
  )
}

function AchievementsPanel({ achievements }: { achievements: AchievementItem[] }) {
  const earned = achievements.filter((item) => item.earned).length
  return (
    <AppWindow title="logros.exe" className="flex flex-col" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <p className="font-mono text-xs text-fg-muted">{`Obtenidos: ${earned}/${achievements.length}`}</p>
      {achievements.length === 0 ? (
        <p className="text-sm text-fg-muted">Todavía no hay logros disponibles.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {achievements.map((item) => (
            <li
              key={item.id}
              data-earned={item.earned ? 'true' : 'false'}
              className={`flex items-start gap-3 rounded-md border border-line p-3 ${item.earned ? '' : 'opacity-50'}`}
            >
              {item.earned ? (
                <Trophy aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-accent" />
              ) : (
                <Lock aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-fg-muted" />
              )}
              <div className="min-w-0">
                <p className="font-medium text-fg">{item.title}</p>
                <p className="text-sm text-fg-muted">{item.description}</p>
                <p className="mt-1 font-mono text-xs text-fg-muted">
                  {item.earned ? `Obtenido el ${formatDateTime(item.earned_at)}` : 'Pendiente'}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </AppWindow>
  )
}

interface HistoryPanelProps {
  items: AttemptHistoryItem[]
  total: number
  loadingMore: boolean
  moreError: string | null
  onLoadMore: () => void
}

function HistoryPanel({ items, total, loadingMore, moreError, onLoadMore }: HistoryPanelProps) {
  return (
    <AppWindow title="historial.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      {items.length === 0 ? (
        <p className="text-sm text-fg-muted">Todavía no tienes intentos. Empieza una misión desde el catálogo.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => {
            const meta = ATTEMPT_STATUS_META[item.status]
            const StatusIcon = meta.icon
            return (
              <li key={item.attempt_id} className="flex flex-col gap-2 rounded-md border border-line p-3 sm:p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-medium text-fg">{item.mission_title}</p>
                  <span className="inline-flex items-center gap-1.5 font-mono text-xs text-fg-muted">
                    <StatusIcon aria-hidden="true" className="size-3.5" />
                    {meta.label}
                  </span>
                  {item.is_replay ? <Badge tone="accent">Repetición</Badge> : null}
                </div>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-xs text-fg-muted sm:grid-cols-4">
                  <div>
                    <dt className="inline">Fecha: </dt>
                    <dd className="inline text-fg">{formatDateTime(item.started_at)}</dd>
                  </div>
                  <div>
                    <dt className="inline">Tiempo: </dt>
                    <dd className="inline text-fg">{formatDuration(item.elapsed_seconds)}</dd>
                  </div>
                  <div>
                    <dt className="inline">Comandos: </dt>
                    <dd className="inline text-fg">{`${item.commands_total} (fallidos ${item.commands_failed})`}</dd>
                  </div>
                  <div>
                    <dt className="inline">Errores de sintaxis: </dt>
                    <dd className="inline text-fg">{item.syntax_errors}</dd>
                  </div>
                  <div>
                    <dt className="inline">Pistas: </dt>
                    <dd className="inline text-fg">{item.hints_used}</dd>
                  </div>
                  <div>
                    <dt className="inline">Intento: </dt>
                    <dd className="inline text-fg">{item.attempt_number}</dd>
                  </div>
                </dl>
              </li>
            )
          })}
        </ul>
      )}

      {items.length < total ? (
        <div className="flex flex-col items-start gap-2">
          <Button variant="secondary" onClick={onLoadMore} disabled={loadingMore} className="px-3 py-2">
            {loadingMore ? 'Cargando…' : 'Cargar más'}
          </Button>
          {moreError ? (
            <p role="alert" className="text-sm text-danger">
              {moreError}
            </p>
          ) : null}
        </div>
      ) : null}
    </AppWindow>
  )
}

function PerformancePanel({ summary }: { summary: PerformanceSummary }) {
  const rows: { label: string; value: string }[] = [
    { label: 'Intentos', value: formatCount(summary.attempts_total) },
    { label: 'Completados', value: formatCount(summary.attempts_completed) },
    { label: 'Abandonados', value: formatCount(summary.attempts_abandoned) },
    { label: 'Caducados', value: formatCount(summary.attempts_expired) },
    { label: 'Repeticiones', value: formatCount(summary.replays) },
    { label: 'Comandos', value: formatCount(summary.commands_total) },
    { label: 'Comandos correctos', value: formatRate(summary.command_success_rate) },
    { label: 'Errores de sintaxis', value: formatCount(summary.syntax_errors) },
    { label: 'Operaciones no válidas', value: formatCount(summary.invalid_operations) },
    { label: 'Solicitudes de ayuda', value: formatCount(summary.help_requests) },
    { label: 'Pistas usadas', value: formatCount(summary.hints_used) },
    { label: 'Tiempo medio por misión', value: formatDuration(summary.average_completion_seconds) },
  ]
  return (
    <AppWindow title="rendimiento.exe" bodyClassName="p-5 sm:p-6">
      <dl className="grid grid-cols-2 gap-3 font-mono text-xs sm:grid-cols-3 lg:grid-cols-4">
        {rows.map((row) => (
          <div key={row.label} className="rounded-md border border-line bg-surface-sunken/60 p-3">
            <dt className="text-fg-muted">{row.label}</dt>
            <dd className="mt-1 text-base text-fg">{row.value}</dd>
          </div>
        ))}
      </dl>
    </AppWindow>
  )
}


/** Indicadores principales con contador animado (Fase 8). */
function DashboardKpis({ overview }: { overview: ProgressOverview }) {
  const rate = overview.performance.command_success_rate
  return (
    <div className="stagger grid grid-cols-2 gap-4 lg:grid-cols-4">
      <StatTile label="XP total" value={overview.xp_total} icon={Sparkles} hint={`Nivel ${overview.level.level}`} />
      <StatTile
        label="Misiones"
        value={overview.missions_completed}
        icon={Target}
        hint={`de ${overview.missions_total} disponibles`}
      />
      <StatTile
        label="Logros"
        value={overview.achievements_earned}
        icon={Award}
        hint={`de ${overview.achievements_total}`}
      />
      <StatTile
        label="Precisión"
        value={rate === null ? null : rate * 100}
        icon={Gauge}
        format={(value) => `${Math.round(value)} %`}
        hint="órdenes correctas"
      />
    </div>
  )
}
