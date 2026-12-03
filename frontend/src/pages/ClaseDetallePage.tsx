import {
  ChartColumn,
  ClipboardCopy,
  GraduationCap,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Plus,
  RefreshCw,
  Settings,
  Trophy,
  UserMinus,
  Users,
} from 'lucide-react'
import { useCallback, useEffect, useId, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { TextAreaField, TextField } from '../components/ui/FormField.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { StatTile } from '../components/ui/StatTile.tsx'
import { ROUTES, attemptPath, editChallengePath, newChallengePath } from '../config/navigation.ts'
import { ChallengeCardView } from '../features/classroom/ChallengeCardView.tsx'
import { ClassAnalyticsView } from '../features/classroom/ClassAnalyticsView.tsx'
import { ClassRankingTable } from '../features/classroom/ClassRankingTable.tsx'
import { MissionConfirmDialog } from '../features/missions/MissionConfirmDialog.tsx'
import {
  archiveChallenge,
  getClass,
  getClassAnalytics,
  getClassRanking,
  leaveClass,
  publishChallenge,
  regenerateInviteCode,
  removeMember,
  startChallenge,
  updateClass,
} from '../services/classroomService.ts'
import { describeMissionError } from '../services/missionsService.ts'
import type { ChallengeCard, ClassAnalytics, ClassDetail, ClassRanking } from '../types/classroom.ts'

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; detail: ClassDetail; ranking: ClassRanking; analytics: ClassAnalytics | null }

const TABS = [
  { id: 'resumen', label: 'Resumen', icon: LayoutDashboard },
  { id: 'estudiantes', label: 'Estudiantes', icon: Users },
  { id: 'retos', label: 'Retos', icon: ListChecks },
  { id: 'ranking', label: 'Ranking', icon: Trophy },
  { id: 'analitica', label: 'Analítica', icon: ChartColumn },
  { id: 'configuracion', label: 'Configuración', icon: Settings },
] as const
type TabId = (typeof TABS)[number]['id']

const pct = (value: number) => `${Math.round(value * 100)} %`

/** Página de una clase: vista del estudiante (retos y ranking) o panel del docente con pestañas. */
export function ClaseDetallePage() {
  const titleId = useId()
  const tabsId = useId()
  const navigate = useNavigate()
  const { classId = '' } = useParams()
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [token, setToken] = useState(0)
  const [tab, setTab] = useState<TabId>('resumen')
  const [busyId, setBusyId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [leaveOpen, setLeaveOpen] = useState(false)
  const [leavePending, setLeavePending] = useState(false)
  const [removeTarget, setRemoveTarget] = useState<string | null>(null)
  const [removePending, setRemovePending] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const load = async () => {
      const detail = await getClass(classId, signal)
      const [ranking, analytics] = await Promise.all([
        getClassRanking(classId, signal),
        detail.role === 'teacher' ? getClassAnalytics(classId, signal) : Promise.resolve(null),
      ])
      if (!signal.aborted) setState({ status: 'ready', detail, ranking, analytics })
    }
    load().catch((err: unknown) => {
      if (!signal.aborted) setState({ status: 'error', message: describeMissionError(err) })
    })
    return () => controller.abort()
  }, [classId, token])

  const reload = useCallback(() => setToken((n) => n + 1), [])

  const setDetail = (detail: ClassDetail) =>
    setState((prev) => (prev.status === 'ready' ? { ...prev, detail } : prev))

  const play = async (challenge: ChallengeCard, preview = false) => {
    setBusyId(challenge.id)
    setActionError(null)
    try {
      const attempt =
        challenge.active_attempt_id && !preview
          ? { attempt_id: challenge.active_attempt_id }
          : await startChallenge(classId, challenge.id, preview)
      navigate(attemptPath(classId, attempt.attempt_id))
    } catch (err) {
      setActionError(describeMissionError(err))
      setBusyId(null)
    }
  }

  const runAction = async (id: string, action: () => Promise<unknown>) => {
    setBusyId(id)
    setActionError(null)
    try {
      await action()
      reload()
    } catch (err) {
      setActionError(describeMissionError(err))
    } finally {
      setBusyId(null)
    }
  }

  const copyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  const confirmLeave = async () => {
    setLeavePending(true)
    try {
      await leaveClass(classId)
      navigate(ROUTES.clases)
    } catch (err) {
      setActionError(describeMissionError(err))
      setLeaveOpen(false)
    } finally {
      setLeavePending(false)
    }
  }

  const confirmRemove = async () => {
    if (!removeTarget) return
    setRemovePending(true)
    try {
      await removeMember(classId, removeTarget)
      setRemoveTarget(null)
      reload()
    } catch (err) {
      setActionError(describeMissionError(err))
      setRemoveTarget(null)
    } finally {
      setRemovePending(false)
    }
  }

  const onTabKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (delta === 0) return
    event.preventDefault()
    const next = TABS[(index + delta + TABS.length) % TABS.length]
    if (next) {
      setTab(next.id)
      document.getElementById(`${tabsId}-${next.id}`)?.focus()
    }
  }

  if (state.status === 'loading') {
    return (
      <SkeletonRegion label="Cargando la clase…" className="flex flex-col gap-4">
        <SkeletonWindow lines={2} />
        <div className="grid gap-4 md:grid-cols-2">
          <SkeletonWindow lines={4} />
          <SkeletonWindow lines={4} />
        </div>
      </SkeletonRegion>
    )
  }

  if (state.status === 'error') {
    return (
      <Callout
        tone="danger"
        title="No se pudo abrir la clase"
        action={
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" onClick={reload}>
              Reintentar
            </Button>
            <Button variant="ghost" size="sm" to={ROUTES.clases}>
              Mis clases
            </Button>
          </div>
        }
      >
        {state.message}
      </Callout>
    )
  }

  const { detail, ranking, analytics } = state
  const teacher = detail.role === 'teacher'

  const challengeGrid = (items: ChallengeCard[], empty: string) =>
    items.length === 0 ? (
      <p className="rounded-md border border-dashed border-line bg-surface-sunken/60 p-5 text-sm text-fg-muted">{empty}</p>
    ) : (
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((challenge) => (
          <li key={challenge.id}>
            <ChallengeCardView
              challenge={challenge}
              role={detail.role}
              busy={busyId === challenge.id}
              editTo={editChallengePath(classId, challenge.id)}
              onStart={() => void play(challenge)}
              onPreview={() => void play(challenge, true)}
              onPublish={() => void runAction(challenge.id, () => publishChallenge(classId, challenge.id))}
              onArchive={() => void runAction(challenge.id, () => archiveChallenge(classId, challenge.id))}
            />
          </li>
        ))}
      </ul>
    )

  const header = (
    <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <PageHeader
        titleId={titleId}
        kicker={teacher ? '// panel del docente' : `// clase de ${detail.teacher_name}`}
        title={detail.name}
        description={detail.description || (teacher ? 'Gestiona tus estudiantes, retos y resultados.' : 'Resuelve los retos de tu docente y sube en el ranking.')}
        icon={GraduationCap}
      />
      <div className="flex shrink-0 flex-wrap gap-2">
        {teacher ? (
          <Button to={newChallengePath(classId)} size="sm">
            <Plus aria-hidden="true" className="size-4" />
            Nuevo reto
          </Button>
        ) : (
          <Button variant="ghost" size="sm" onClick={() => setLeaveOpen(true)}>
            <LogOut aria-hidden="true" className="size-4" />
            Salir de la clase
          </Button>
        )}
      </div>
    </div>
  )

  const errorBanner = actionError ? (
    <Callout tone="danger" title="No se pudo completar la acción">
      {actionError}
    </Callout>
  ) : null

  if (!teacher) {
    const published = detail.challenges
    return (
      <section aria-labelledby={titleId} className="flex flex-col gap-6">
        {header}
        {errorBanner}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <StatTile label="Mis puntos de clase" value={detail.my_points ?? 0} icon={Trophy} />
          <StatTile label="Mi posición" value={detail.my_position} icon={ChartColumn} format={(v) => `${v}.º`} />
          <StatTile label="Retos" value={published.length} icon={ListChecks} />
          <StatTile
            label="Completados"
            value={published.filter((c) => c.my_state === 'completed').length}
            icon={ListChecks}
          />
        </div>
        <p className="text-xs text-fg-muted">
          Los puntos de clase son independientes de tu XP global: solo cuentan en el ranking de esta clase.
        </p>
        <div className="flex flex-col gap-3">
          <h2 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Retos</h2>
          {challengeGrid(published, 'Tu docente aún no ha publicado retos.')}
        </div>
        <AppWindow title="ranking.clase" bodyClassName="p-5 sm:p-6">
          <h2 className="mb-3 text-base font-semibold text-fg">Ranking de la clase</h2>
          <ClassRankingTable ranking={ranking} />
        </AppWindow>
        <MissionConfirmDialog
          open={leaveOpen}
          title="¿Salir de la clase?"
          icon={LogOut}
          confirmLabel="Sí, salir"
          pendingLabel="Saliendo…"
          description="Dejarás de ver sus retos y su ranking. Tus puntos se conservan si vuelves con el código."
          pending={leavePending}
          error={null}
          onCancel={() => setLeaveOpen(false)}
          onConfirm={() => void confirmLeave()}
        />
      </section>
    )
  }

  const published = detail.challenges.filter((c) => c.status === 'published')
  const drafts = detail.challenges.filter((c) => c.status === 'draft')
  const archived = detail.challenges.filter((c) => c.status === 'archived')

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      {header}

      <div
        role="tablist"
        aria-label="Secciones de la clase"
        className="glass -mx-1 flex gap-1 overflow-x-auto rounded-lg border border-line p-1"
      >
        {TABS.map((item, index) => {
          const Icon = item.icon
          const selected = tab === item.id
          return (
            <button
              key={item.id}
              id={`${tabsId}-${item.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={`${tabsId}-${item.id}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => setTab(item.id)}
              onKeyDown={(event) => onTabKey(event, index)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-3 py-2 text-sm transition-colors ${
                selected ? 'bg-accent-soft text-accent' : 'text-fg-muted hover:bg-surface-overlay/60 hover:text-fg'
              }`}
            >
              <Icon aria-hidden="true" className="size-4" />
              {item.label}
            </button>
          )
        })}
      </div>

      {errorBanner}

      <div role="tabpanel" id={`${tabsId}-${tab}-panel`} aria-labelledby={`${tabsId}-${tab}`} className="flex flex-col gap-6">
        {tab === 'resumen' ? (
          <>
            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
              <AppWindow title="invitacion.key" bodyClassName="flex flex-col gap-3 p-5">
                <h2 className="text-sm font-semibold text-fg">Código de invitación</h2>
                <p className="font-mono text-2xl tracking-[0.2em] break-all text-accent sm:text-3xl">{detail.invite_code}</p>
                <p className="text-xs text-fg-muted">
                  {detail.invite_enabled
                    ? 'Compártelo con tus estudiantes para que se unan desde «Clases».'
                    : 'Las invitaciones están desactivadas: nadie puede unirse.'}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" size="sm" onClick={() => void copyCode(detail.invite_code ?? '')}>
                    <ClipboardCopy aria-hidden="true" className="size-3.5" />
                    {copied ? 'Copiado' : 'Copiar'}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={busyId === 'code'}
                    onClick={() => void runAction('code', () => regenerateInviteCode(classId).then(setDetail))}
                  >
                    <RefreshCw aria-hidden="true" className="size-3.5" />
                    Nuevo código
                  </Button>
                </div>
              </AppWindow>
              <div className="grid grid-cols-2 gap-3 2xl:grid-cols-4">
                <StatTile label="Estudiantes" value={detail.members} icon={Users} />
                <StatTile label="Retos publicados" value={published.length} icon={ListChecks} />
                <StatTile label="Finalización" value={analytics?.completion_rate ?? null} icon={ChartColumn} format={pct} />
                <StatTile label="Activos (7 días)" value={analytics?.active_students ?? null} icon={Users} />
              </div>
            </div>
            {detail.challenges.length === 0 ? (
              <Callout
                tone="info"
                title="Crea tu primer reto"
                action={
                  <Button size="sm" to={newChallengePath(classId)}>
                    Nuevo reto
                  </Button>
                }
              >
                Diseña un entorno de archivos, define los objetivos y pruébalo antes de publicarlo.
              </Callout>
            ) : null}
            <AppWindow title="top.clase" bodyClassName="p-5 sm:p-6">
              <h2 className="mb-3 text-base font-semibold text-fg">Ranking</h2>
              <ClassRankingTable ranking={{ ...ranking, items: ranking.items.slice(0, 5) }} />
            </AppWindow>
          </>
        ) : null}

        {tab === 'estudiantes' ? (
          <AppWindow title="estudiantes.db" bodyClassName="p-5 sm:p-6">
            <h2 className="mb-3 text-base font-semibold text-fg">Estudiantes ({ranking.total})</h2>
            {ranking.items.length === 0 ? (
              <p className="text-sm text-fg-muted">Comparte el código {detail.invite_code} para que se unan.</p>
            ) : (
              <ul className="flex flex-col divide-y divide-line/60">
                {ranking.items.map((row) => {
                  const stats = analytics?.students.find((s) => s.username === row.username)
                  return (
                    <li key={row.username} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-fg">
                          {row.display_name}{' '}
                          <span className="font-mono text-xs text-fg-muted">@{row.username}</span>
                          {stats?.needs_support ? (
                            <span className="ml-2">
                              <Badge tone="warning">Podría necesitar apoyo</Badge>
                            </span>
                          ) : null}
                        </p>
                        <p className="font-mono text-xs text-fg-muted">
                          {row.points} pts · {row.challenges_completed} retos
                          {stats ? ` · ${stats.attempts} intentos · ${stats.hints_used} pistas` : ''}
                        </p>
                      </div>
                      <Button variant="ghost" size="sm" onClick={() => setRemoveTarget(row.username)}>
                        <UserMinus aria-hidden="true" className="size-3.5" />
                        Quitar
                      </Button>
                    </li>
                  )
                })}
              </ul>
            )}
          </AppWindow>
        ) : null}

        {tab === 'retos' ? (
          <>
            <div className="flex flex-col gap-3">
              <h2 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Publicados</h2>
              {challengeGrid(published, 'No hay retos publicados.')}
            </div>
            <div className="flex flex-col gap-3">
              <h2 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Borradores</h2>
              {challengeGrid(drafts, 'No hay borradores. Usa «Nuevo reto» para diseñar uno.')}
            </div>
            {archived.length > 0 ? (
              <div className="flex flex-col gap-3">
                <h2 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Archivados</h2>
                {challengeGrid(archived, '')}
              </div>
            ) : null}
          </>
        ) : null}

        {tab === 'ranking' ? (
          <AppWindow title="ranking.clase" bodyClassName="p-5 sm:p-6">
            <h2 className="mb-1 text-base font-semibold text-fg">Ranking de la clase</h2>
            <p className="mb-3 text-xs text-fg-muted">Separado de la XP global: solo cuenta lo conseguido en esta clase.</p>
            <ClassRankingTable ranking={ranking} />
          </AppWindow>
        ) : null}

        {tab === 'analitica' ? (
          analytics ? <ClassAnalyticsView data={analytics} /> : <p className="text-sm text-fg-muted">Sin datos.</p>
        ) : null}

        {tab === 'configuracion' ? (
          <ClassSettings key={detail.id + detail.name} detail={detail} onSaved={setDetail} />
        ) : null}
      </div>

      <MissionConfirmDialog
        open={removeTarget !== null}
        title="¿Quitar al estudiante?"
        icon={UserMinus}
        confirmLabel="Sí, quitar"
        pendingLabel="Quitando…"
        description={`@${removeTarget ?? ''} dejará de ver la clase. Sus puntos se conservan si vuelve a unirse.`}
        pending={removePending}
        error={null}
        onCancel={() => setRemoveTarget(null)}
        onConfirm={() => void confirmRemove()}
      />
    </section>
  )
}

interface ClassSettingsProps {
  detail: ClassDetail
  onSaved: (detail: ClassDetail) => void
}

function ClassSettings({ detail, onSaved }: ClassSettingsProps) {
  const [name, setName] = useState(detail.name)
  const [description, setDescription] = useState(detail.description)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const save = async (changes: Parameters<typeof updateClass>[1]) => {
    setPending(true)
    setError(null)
    setSaved(false)
    try {
      onSaved(await updateClass(detail.id, changes))
      setSaved(true)
    } catch (err) {
      setError(describeMissionError(err))
    } finally {
      setPending(false)
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    void save({ name: name.trim(), description: description.trim() })
  }

  const toggle = (label: string, help: string, checked: boolean, onChange: (value: boolean) => void) => (
    <label className="flex items-start gap-3 rounded-md border border-line bg-surface-sunken/50 p-3">
      <input
        type="checkbox"
        className="mt-1 size-4 accent-[var(--color-accent)]"
        checked={checked}
        disabled={pending}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span className="flex flex-col gap-0.5">
        <span className="text-sm font-medium text-fg">{label}</span>
        <span className="text-xs text-fg-muted">{help}</span>
      </span>
    </label>
  )

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <AppWindow title="clase.conf" bodyClassName="p-5 sm:p-6">
        <form onSubmit={submit} className="flex flex-col gap-3">
          <h2 className="text-base font-semibold text-fg">Datos de la clase</h2>
          <TextField label="Nombre" value={name} onChange={(e) => setName(e.target.value)} minLength={3} maxLength={80} />
          <TextAreaField
            label="Descripción"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={500}
            rows={3}
          />
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={pending || name.trim().length < 3}>
              Guardar
            </Button>
            {saved ? (
              <span role="status" className="text-sm text-success">
                Guardado
              </span>
            ) : null}
          </div>
          {error ? (
            <p role="alert" className="text-sm text-danger">
              {error}
            </p>
          ) : null}
        </form>
      </AppWindow>
      <AppWindow title="opciones.conf" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
        <h2 className="text-base font-semibold text-fg">Opciones</h2>
        {toggle(
          'Permitir unirse con el código',
          'Desactívalo cuando la clase esté completa.',
          detail.invite_enabled ?? false,
          (value) => void save({ invite_enabled: value }),
        )}
        {toggle(
          'Bonificación adaptativa (experimental)',
          'Un modelo Gradient Boosting estima la dificultad de cada reto para el estudiante y añade puntos extra moderados. Nunca quita puntos. El modelo se entrenó con datos sintéticos.',
          detail.adaptive_enabled,
          (value) => void save({ adaptive_enabled: value }),
        )}
        {toggle(
          'Clase archivada',
          'Los estudiantes dejan de verla. Puedes reactivarla cuando quieras.',
          detail.status === 'archived',
          (value) => void save({ status: value ? 'archived' : 'active' }),
        )}
      </AppWindow>
    </div>
  )
}
