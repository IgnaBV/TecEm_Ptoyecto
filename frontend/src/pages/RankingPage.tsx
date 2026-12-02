import { Crown, Medal, Trophy, TrendingUp } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { Skeleton, SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { Tilt3D } from '../components/ui/Tilt3D.tsx'
import { AdaptivePanel } from '../features/ranking/AdaptivePanel.tsx'
import { describeMissionError } from '../services/missionsService.ts'
import { getAdaptiveOverview, getRanking } from '../services/rankingService.ts'
import type { AdaptiveOverview, RankingEntry, RankingMe, RankingResponse } from '../types/ranking.ts'

export const RANKING_PAGE_SIZE = 25

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; ranking: RankingResponse; items: RankingEntry[]; adaptive: AdaptiveOverview | null }

/** Ranking competitivo y gamificación adaptativa (Fase 7). */
export function RankingPage() {
  const titleId = useId()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [token, setToken] = useState(0)
  const [loadingMore, setLoadingMore] = useState(false)
  const [moreError, setMoreError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      getRanking({ limit: RANKING_PAGE_SIZE, offset: 0 }, signal),
      // La bonificación es complementaria: si falla, el ranking se muestra igual.
      getAdaptiveOverview(signal).catch(() => null),
    ]).then(
      ([ranking, adaptive]) => {
        if (!signal.aborted) setState({ status: 'ready', ranking, items: ranking.items, adaptive })
      },
      (err: unknown) => {
        if (!signal.aborted) setState({ status: 'error', message: describeMissionError(err) })
      },
    )
    return () => controller.abort()
  }, [token])

  const loadMore = async () => {
    if (state.status !== 'ready') return
    setLoadingMore(true)
    setMoreError(null)
    try {
      const page = await getRanking({ limit: RANKING_PAGE_SIZE, offset: state.items.length })
      setState((prev) => (prev.status === 'ready' ? { ...prev, items: [...prev.items, ...page.items] } : prev))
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
        kicker="// ranking · competencia sana"
        title="Ranking"
        description="Clasificación por XP y misiones completadas. La IA reparte bonificaciones para que quien va detrás pueda alcanzar al resto."
        icon={Trophy}
      />

      {state.status === 'loading' ? (
        <SkeletonRegion label="Cargando el ranking…" className="flex flex-col gap-6">
          <div className="grid gap-4 sm:grid-cols-3">
            {[0, 1, 2].map((key) => (
              <Skeleton key={key} className="h-40 w-full rounded-window" />
            ))}
          </div>
          <SkeletonWindow lines={6} />
        </SkeletonRegion>
      ) : null}

      {state.status === 'error' ? (
        <Callout
          tone="danger"
          title="No se pudo cargar el ranking"
          action={
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setState({ status: 'loading' })
                setToken((n) => n + 1)
              }}
            >
              Reintentar
            </Button>
          }
        >
          {state.message}
        </Callout>
      ) : null}

      {state.status === 'ready' ? (
        <>
          <Podium entries={state.ranking.items.slice(0, 3)} />
          <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
            {state.ranking.me ? <MyPosition me={state.ranking.me} total={state.ranking.total} /> : null}
            {state.adaptive ? <AdaptivePanel overview={state.adaptive} /> : null}
          </div>
          <RankingTable
            items={state.items}
            total={state.ranking.total}
            loadingMore={loadingMore}
            moreError={moreError}
            onLoadMore={() => void loadMore()}
          />
        </>
      ) : null}
    </section>
  )
}

const PODIUM_STYLE = [
  { icon: Crown, label: '1.º', height: 'sm:min-h-52', ring: 'border-accent/70 glow-accent', order: 'sm:order-2' },
  { icon: Medal, label: '2.º', height: 'sm:min-h-44 sm:mt-8', ring: 'border-line', order: 'sm:order-1' },
  { icon: Medal, label: '3.º', height: 'sm:min-h-40 sm:mt-12', ring: 'border-line', order: 'sm:order-3' },
] as const

function Podium({ entries }: { entries: RankingEntry[] }) {
  if (entries.length === 0) {
    return <Callout tone="info">Todavía no hay estudiantes en el ranking.</Callout>
  }
  return (
    <ol aria-label="Podio" className="stagger grid gap-4 sm:grid-cols-3 sm:items-start">
      {entries.map((entry, index) => {
        const style = PODIUM_STYLE[index] ?? PODIUM_STYLE[2]
        const Icon = style.icon
        return (
          <li key={entry.username} className={style.order}>
            <Tilt3D max={12} className="h-full">
              <div
                className={`glass relative flex h-full flex-col items-center gap-2 overflow-hidden rounded-window border p-5 text-center ${style.height} ${style.ring}`}
              >
                <span aria-hidden="true" className="pointer-events-none absolute -top-16 size-40 rounded-full bg-accent/15 blur-3xl" />
                <Icon aria-hidden="true" className={`size-8 ${index === 0 ? 'text-accent animate-float' : 'text-fg-muted'}`} />
                <span className="font-mono text-xs text-fg-muted">{style.label}</span>
                <Avatar name={entry.display_name} highlight={index === 0} />
                <p className="max-w-full truncate font-semibold text-fg">
                  {entry.display_name}
                  {entry.is_me ? <span className="text-accent"> (tú)</span> : null}
                </p>
                <p className="font-mono text-xs text-fg-muted">@{entry.username}</p>
                <p className="mt-auto text-2xl font-bold text-accent tabular-nums">{`${entry.xp_total} XP`}</p>
                <p className="font-mono text-[11px] text-fg-muted">{`Nivel ${entry.level} · ${entry.level_title}`}</p>
              </div>
            </Tilt3D>
          </li>
        )
      })}
    </ol>
  )
}

function Avatar({ name, highlight = false }: { name: string; highlight?: boolean }) {
  const initials =
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join('') || '?'
  return (
    <span
      aria-hidden="true"
      className={`flex size-12 items-center justify-center rounded-full border font-mono text-sm font-bold ${
        highlight ? 'border-accent bg-accent text-on-accent' : 'border-line bg-surface-overlay text-fg'
      }`}
    >
      {initials}
    </span>
  )
}

function MyPosition({ me, total }: { me: RankingMe; total: number }) {
  const percent = Math.round(me.standing * 100)
  return (
    <AppWindow title="mi_posicion.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex items-center gap-4">
        <span className="flex size-16 shrink-0 items-center justify-center rounded-window border border-accent/50 bg-accent-soft text-2xl font-bold text-accent animate-glow">
          {`#${me.position}`}
        </span>
        <div className="min-w-0">
          <p className="text-lg font-semibold text-fg">{`Puesto ${me.position} de ${total}`}</p>
          <p className="font-mono text-xs text-fg-muted">{`${me.xp_total} XP · ${me.missions_completed} misiones · nivel ${me.level}`}</p>
        </div>
      </div>
      <div className="flex flex-col gap-1.5">
        <div
          role="progressbar"
          aria-label="Posición relativa en el ranking"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          aria-valuetext={`Por delante del ${percent} % de la clasificación`}
          className="h-2.5 overflow-hidden rounded-full bg-surface-overlay"
        >
          <div className="h-full origin-left rounded-full bg-accent [animation:bar-grow_0.9s_ease-out_both]" style={{ width: `${percent}%` }} />
        </div>
        <p className="text-sm text-fg-muted">
          {me.xp_to_next_position === null ? (
            'Vas en cabeza. ¡Defiende tu puesto!'
          ) : (
            <span className="inline-flex items-center gap-1.5">
              <TrendingUp aria-hidden="true" className="size-4 text-accent" />
              {`Te faltan ${me.xp_to_next_position} XP para subir un puesto.`}
            </span>
          )}
        </p>
      </div>
    </AppWindow>
  )
}

interface RankingTableProps {
  items: RankingEntry[]
  total: number
  loadingMore: boolean
  moreError: string | null
  onLoadMore: () => void
}

function RankingTable({ items, total, loadingMore, moreError, onLoadMore }: RankingTableProps) {
  return (
    <AppWindow title="clasificacion.exe" bodyClassName="flex flex-col gap-4 p-3 sm:p-5">
      {/* Escritorio y tablet: tabla. Móvil: tarjetas. */}
      <div className="hidden overflow-x-auto sm:block">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Clasificación de estudiantes</caption>
          <thead className="font-mono text-[11px] tracking-wider text-fg-muted uppercase">
            <tr>
              <th scope="col" className="px-3 py-2">#</th>
              <th scope="col" className="px-3 py-2">Estudiante</th>
              <th scope="col" className="px-3 py-2">Nivel</th>
              <th scope="col" className="px-3 py-2 text-right">Misiones</th>
              <th scope="col" className="px-3 py-2 text-right">Logros</th>
              <th scope="col" className="px-3 py-2 text-right">XP</th>
            </tr>
          </thead>
          <tbody className="stagger">
            {items.map((entry) => (
              <tr
                key={entry.username}
                aria-current={entry.is_me ? 'true' : undefined}
                className={`border-t border-line/60 transition-colors hover:bg-surface-overlay/40 ${entry.is_me ? 'bg-accent-soft' : ''}`}
              >
                <td className="px-3 py-2.5 font-mono text-fg-muted">{entry.position}</td>
                <td className="px-3 py-2.5">
                  <span className="flex items-center gap-3">
                    <Avatar name={entry.display_name} highlight={entry.is_me} />
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-fg">
                        {entry.display_name}
                        {entry.is_me ? <span className="ml-2"><Badge tone="accent">tú</Badge></span> : null}
                      </span>
                      <span className="block font-mono text-xs text-fg-muted">@{entry.username}</span>
                    </span>
                  </span>
                </td>
                <td className="px-3 py-2.5 text-fg-muted">{`${entry.level} · ${entry.level_title}`}</td>
                <td className="px-3 py-2.5 text-right font-mono text-fg">{entry.missions_completed}</td>
                <td className="px-3 py-2.5 text-right font-mono text-fg">{entry.achievements}</td>
                <td className="px-3 py-2.5 text-right font-mono font-semibold text-accent">{entry.xp_total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="stagger flex flex-col gap-2 sm:hidden">
        {items.map((entry) => (
          <li
            key={entry.username}
            aria-current={entry.is_me ? 'true' : undefined}
            className={`flex items-center gap-3 rounded-md border p-3 ${entry.is_me ? 'border-accent/50 bg-accent-soft' : 'border-line'}`}
          >
            <span className="w-7 font-mono text-sm text-fg-muted">{entry.position}</span>
            <Avatar name={entry.display_name} highlight={entry.is_me} />
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium text-fg">{entry.display_name}</span>
              <span className="block font-mono text-[11px] text-fg-muted">{`Nv ${entry.level} · ${entry.missions_completed} misiones`}</span>
            </span>
            <span className="font-mono text-sm font-semibold text-accent">{entry.xp_total}</span>
          </li>
        ))}
      </ul>

      {items.length < total ? (
        <div className="flex flex-col items-start gap-2 px-2">
          <Button variant="secondary" size="sm" onClick={onLoadMore} loading={loadingMore}>
            {loadingMore ? 'Cargando…' : 'Ver más'}
          </Button>
          {moreError ? <Callout tone="danger">{moreError}</Callout> : null}
        </div>
      ) : null}
    </AppWindow>
  )
}
