import { Swords } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { loginPathFor } from '../auth/nextPath.ts'
import { Button } from '../components/ui/Button.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { ActiveAttemptDialog } from '../features/missions/ActiveAttemptDialog.tsx'
import { MissionCard } from '../features/missions/MissionCard.tsx'
import { ROUTES } from '../config/navigation.ts'
import {
  abandonAttempt,
  activeAttemptConflict,
  describeMissionError,
  getCatalog,
  startMission,
} from '../services/missionsService.ts'
import type { ActiveAttemptConflict, MissionCatalogResponse, MissionSummary } from '../types/missions.ts'

interface PendingConflict {
  requestedId: string
  requestedTitle: string
  active: ActiveAttemptConflict
}

type CatalogState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; catalog: MissionCatalogResponse }

/** Catálogo de misiones por capítulos, con el estado del estudiante si ha iniciado sesión. */
export function MisionesPage() {
  const titleId = useId()
  const navigate = useNavigate()
  const [state, setState] = useState<CatalogState>({ status: 'loading' })
  const [loadToken, setLoadToken] = useState(0)
  const [startingId, setStartingId] = useState<string | null>(null)
  const [startError, setStartError] = useState<string | null>(null)
  const [conflict, setConflict] = useState<PendingConflict | null>(null)
  const [conflictPending, setConflictPending] = useState(false)
  const [conflictError, setConflictError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getCatalog(controller.signal).then(
      (catalog) => {
        if (!controller.signal.aborted) setState({ status: 'ready', catalog })
      },
      (err: unknown) => {
        if (!controller.signal.aborted) setState({ status: 'error', message: describeMissionError(err) })
      },
    )
    return () => controller.abort()
  }, [loadToken])

  const retryCatalog = () => {
    setState({ status: 'loading' })
    setLoadToken((n) => n + 1)
  }

  const start = async (mission: MissionSummary) => {
    setStartingId(mission.id)
    setStartError(null)
    try {
      await startMission(mission.id)
      navigate(ROUTES.misionActiva)
    } catch (err) {
      const active = activeAttemptConflict(err)
      if (active) setConflict({ requestedId: mission.id, requestedTitle: mission.title, active })
      else setStartError(describeMissionError(err))
    } finally {
      setStartingId(null)
    }
  }

  const switchMission = async () => {
    if (!conflict) return
    setConflictPending(true)
    setConflictError(null)
    try {
      await abandonAttempt(conflict.active.active_attempt_id)
    } catch (err) {
      setConflictError(describeMissionError(err))
      setConflictPending(false)
      return
    }
    try {
      await startMission(conflict.requestedId)
      navigate(ROUTES.misionActiva)
    } catch (err) {
      const again = activeAttemptConflict(err)
      if (again) setConflict({ ...conflict, active: again })
      else {
        setConflict(null)
        setStartError(describeMissionError(err))
      }
    } finally {
      setConflictPending(false)
    }
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-8">
      <PageHeader
        titleId={titleId}
        kicker="// misiones · ruta de aprendizaje"
        title="Misiones"
        description="Retos guiados sobre el sistema de archivos y la terminal. Cada misión se comprueba en el servidor."
        icon={Swords}
      />

      {state.status === 'loading' ? (
        <p role="status" className="font-mono text-sm text-fg-muted">
          Cargando misiones…
        </p>
      ) : null}

      {state.status === 'error' ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-sm text-danger">{state.message}</p>
          <Button variant="secondary" onClick={retryCatalog} className="px-3 py-2">
            Reintentar
          </Button>
        </div>
      ) : null}

      {state.status === 'ready' ? (
        <>
          {!state.catalog.authenticated ? (
            <div className="flex flex-col gap-3 rounded-md border border-accent/40 bg-accent-soft px-4 py-3 text-sm text-fg sm:flex-row sm:items-center sm:justify-between">
              <p>
                Inicia sesión para empezar misiones y guardar tu progreso.{' '}
                <Link to={loginPathFor(ROUTES.misiones)} className="font-medium text-accent underline underline-offset-4">
                  Ir a acceso
                </Link>
              </p>
            </div>
          ) : null}

          {state.catalog.progress ? (
            <div className="flex flex-col gap-2">
              <p className="font-mono text-xs text-fg-muted">
                {`Progreso general: ${state.catalog.progress.completed}/${state.catalog.progress.total} misiones`}
              </p>
              <div
                role="progressbar"
                aria-label="Progreso general de misiones"
                aria-valuemin={0}
                aria-valuemax={state.catalog.progress.total}
                aria-valuenow={state.catalog.progress.completed}
                className="h-2 w-full max-w-md overflow-hidden rounded-full bg-surface-overlay"
              >
                <div
                  className="h-full bg-accent"
                  style={{
                    width: `${state.catalog.progress.total > 0 ? (state.catalog.progress.completed / state.catalog.progress.total) * 100 : 0}%`,
                  }}
                />
              </div>
            </div>
          ) : null}

          {startError ? (
            <p role="alert" className="text-sm text-danger">
              {startError}
            </p>
          ) : null}

          {state.catalog.chapters.map((chapter) => {
            const chapterId = `${titleId}-chapter-${chapter.chapter}`
            return (
              <section key={chapter.chapter} aria-labelledby={chapterId} className="flex flex-col gap-4">
                <header>
                  <p className="font-mono text-xs tracking-wider text-accent uppercase">
                    {`// capítulo ${chapter.chapter}`}
                  </p>
                  <h2 id={chapterId} className="mt-1 text-2xl font-bold tracking-tight text-fg">
                    {chapter.title}
                  </h2>
                </header>
                <ol className="flex flex-col gap-3">
                  {chapter.missions.map((mission) => (
                    <li key={mission.id}>
                      <MissionCard
                        mission={mission}
                        authenticated={state.catalog.authenticated}
                        starting={startingId === mission.id}
                        onStart={(item) => void start(item)}
                      />
                    </li>
                  ))}
                </ol>
              </section>
            )
          })}
        </>
      ) : null}

      <ActiveAttemptDialog
        requestedTitle={conflict?.requestedTitle ?? null}
        pending={conflictPending}
        error={conflictError}
        onContinue={() => navigate(ROUTES.misionActiva)}
        onSwitch={() => void switchMission()}
        onCancel={() => {
          setConflict(null)
          setConflictError(null)
        }}
      />
    </section>
  )
}
