import { useEffect, useState } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Callout } from '../../components/ui/Callout.tsx'
import { SkeletonRegion, SkeletonWindow } from '../../components/ui/Skeleton.tsx'
import { getAnalytics } from '../../services/rankingService.ts'
import type { AnalyticsResponse } from '../../types/ranking.ts'
import { AreaChart, ColumnChart, DonutChart } from '../charts/Charts.tsx'

type State = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: AnalyticsResponse }

const dayLabel = (iso: string) => {
  const date = new Date(`${iso}T00:00:00`)
  return Number.isNaN(date.getTime())
    ? iso
    : new Intl.DateTimeFormat('es-ES', { day: '2-digit', month: 'short' }).format(date)
}

/** Gráficas del dashboard (Fase 8). Se cargan aparte: si fallan, el resto del progreso sigue visible. */
export function AnalyticsSection() {
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    getAnalytics(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setState({ status: 'ready', data })
      },
      () => {
        if (!controller.signal.aborted) setState({ status: 'error' })
      },
    )
    return () => controller.abort()
  }, [])

  if (state.status === 'loading') {
    return (
      <SkeletonRegion label="Cargando las gráficas…" className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <SkeletonWindow lines={5} />
        <SkeletonWindow lines={5} />
      </SkeletonRegion>
    )
  }
  if (state.status === 'error') {
    return <Callout tone="warning">Las gráficas no están disponibles ahora mismo. El resto de tu progreso sí.</Callout>
  }

  const { data } = state
  const timeline = data.xp_timeline.map((point) => ({ label: dayLabel(point.day), value: point.cumulative }))
  const attempted = data.missions.filter((mission) => mission.attempts > 0)
  const columns = (attempted.length > 0 ? attempted : data.missions.slice(0, 6)).map((mission) => ({
    label: `M${String(data.missions.indexOf(mission) + 1).padStart(2, '0')}`,
    title: mission.title,
    primary: mission.commands_total - mission.commands_failed,
    secondary: mission.commands_failed,
  }))
  const totalAttempts = Object.values(data.status_counts).reduce((sum, value) => sum + value, 0)
  const bonus = data.xp_by_reason['adaptive_bonus'] ?? 0

  return (
    <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
      <AppWindow title="xp_en_el_tiempo.exe" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-fg">Evolución de tu XP</h2>
          <p className="font-mono text-xs text-fg-muted">
            {`base ${data.xp_by_reason['mission_completion'] ?? 0} · bonus IA `}
            <span className="text-accent">{`+${bonus}`}</span>
          </p>
        </div>
        <AreaChart title="XP acumulada por día" points={timeline} unit=" XP" />
      </AppWindow>

      <AppWindow title="intentos.exe" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <h2 className="text-lg font-semibold text-fg">Tus intentos</h2>
        <DonutChart
          title="Intentos por estado"
          centerValue={String(totalAttempts)}
          centerLabel="intentos"
          slices={[
            { label: 'Completados', value: data.status_counts.completed, tone: 'success' },
            { label: 'En curso', value: data.status_counts.active, tone: 'accent' },
            { label: 'Abandonados', value: data.status_counts.abandoned, tone: 'warning' },
            { label: 'Caducados', value: data.status_counts.expired, tone: 'danger' },
          ]}
        />
      </AppWindow>

      <AppWindow title="comandos_por_mision.exe" className="lg:col-span-2" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-fg">Comandos por misión</h2>
          <p className="font-mono text-xs text-fg-muted">
            {`${data.commands.syntax_errors} errores de sintaxis · ${data.commands.invalid_operations} operaciones no válidas`}
          </p>
        </div>
        <ColumnChart
          title="Comandos correctos y fallidos por misión"
          data={columns}
          primaryLabel="Correctos"
          secondaryLabel="Fallidos"
        />
      </AppWindow>
    </div>
  )
}
