import { Ban, BookOpen, Flag, MessageSquareText, RotateCcw, Swords } from 'lucide-react'
import { useCallback, useId, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { CommandHelpDialog } from '../features/lab/CommandHelpDialog.tsx'
import { LabInfoPanel } from '../features/lab/LabInfoPanel.tsx'
import { LabWorkspace, XL_SCREEN_QUERY } from '../features/lab/LabWorkspace.tsx'
import { useTerminalInsert } from '../features/lab/useTerminalInsert.ts'
import { MissionConfirmDialog } from '../features/missions/MissionConfirmDialog.tsx'
import { MissionPanel } from '../features/missions/MissionPanel.tsx'
import { MissionSummaryDialog } from '../features/missions/MissionSummaryDialog.tsx'
import { ROUTES } from '../config/navigation.ts'
import { useMediaQuery } from '../hooks/useMediaQuery.ts'
import { useMissionAttempt } from '../hooks/useMissionAttempt.ts'
import { useTutor } from '../hooks/useTutor.ts'
import { getCommands } from '../services/labService.ts'
import { describeMissionError, startMission } from '../services/missionsService.ts'
import type { LabCommandInfo } from '../types/lab.ts'
import type { LabCommandsStatus } from '../hooks/useLabSession.ts'

/** Misión en curso: terminal del entorno de la misión, explorador, tutor y panel de objetivos. */
export function MisionActivaPage() {
  const titleId = useId()
  const navigate = useNavigate()
  const run = useMissionAttempt()
  const [tutorOpen, setTutorOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [commands, setCommands] = useState<readonly LabCommandInfo[] | null>(null)
  const [commandsStatus, setCommandsStatus] = useState<LabCommandsStatus>('idle')
  const [restartOpen, setRestartOpen] = useState(false)
  const [abandonOpen, setAbandonOpen] = useState(false)
  const [nextPending, setNextPending] = useState(false)
  const [nextError, setNextError] = useState<string | null>(null)
  const tutorPanelId = useId()
  const tutorHeadingId = useId()
  const isXl = useMediaQuery(XL_SCREEN_QUERY)

  const closeTutor = useCallback(() => setTutorOpen(false), [])
  const closeTutorIfNarrow = useCallback(() => {
    if (!isXl) setTutorOpen(false)
  }, [isXl])
  const insert = useTerminalInsert(closeTutorIfNarrow)

  const tutor = useTutor({
    sessionId: run.attempt?.environment_id ?? null,
    epoch: run.epoch,
    connection: run.connection,
    open: tutorOpen,
    historyLength: run.history.length,
    getCredentials: run.getCredentials,
    onSessionInvalid: () => void run.refreshAttempt(),
    // Una respuesta del tutor que cuesta la bonificación refresca el estado de autonomía del panel.
    onAutonomyAffected: () => void run.refreshAttempt(),
    // 409 attempt_not_active: el intento ya no está activo; se refresca para mostrar su estado real.
    onAttemptNotActive: () => void run.refreshAttempt(),
  })

  const openHelp = useCallback(() => {
    setHelpOpen(true)
    if (commandsStatus === 'idle' || commandsStatus === 'error') {
      setCommandsStatus('loading')
      getCommands().then(
        (data) => {
          setCommands(data.commands)
          setCommandsStatus('ready')
        },
        () => setCommandsStatus('error'),
      )
    }
  }, [commandsStatus])

  const attempt = run.attempt
  const heading = attempt?.mission.title ?? 'Misión activa'
  const nextMission = run.summary?.next_mission ?? null
  const nextAvailable = nextMission && nextMission.status === 'available' ? nextMission : null

  const confirmRestart = async () => {
    const ok = await run.restart()
    if (ok) setRestartOpen(false)
  }

  const confirmAbandon = async () => {
    const ok = await run.abandon()
    if (ok) navigate(ROUTES.misiones)
  }

  const startNext = async () => {
    if (!nextAvailable) return
    setNextPending(true)
    setNextError(null)
    try {
      await startMission(nextAvailable.id)
      run.dismissSummary()
      run.reload()
    } catch (err) {
      setNextError(describeMissionError(err))
    } finally {
      setNextPending(false)
    }
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <PageHeader
          titleId={titleId}
          kicker="// misión activa"
          title={heading}
          description={attempt?.mission.summary ?? 'Practica en tu entorno de misión. Lo que hagas aquí solo afecta a esta misión.'}
          icon={Swords}
        />
        <div className="flex shrink-0 flex-wrap gap-2">
          <Button
            variant={tutorOpen ? 'primary' : 'secondary'}
            onClick={() => setTutorOpen((open) => !open)}
            aria-expanded={tutorOpen}
            aria-controls={tutorPanelId}
            disabled={run.status !== 'ready'}
            className="px-3 py-2"
          >
            <MessageSquareText aria-hidden="true" className="size-4" />
            Tutor
          </Button>
          <Button variant="secondary" onClick={openHelp} className="px-3 py-2">
            <BookOpen aria-hidden="true" className="size-4" />
            Comandos
          </Button>
          <Button variant="secondary" to={ROUTES.misiones} className="px-3 py-2">
            <Flag aria-hidden="true" className="size-4" />
            Misiones
          </Button>
        </div>
      </div>

      {run.status === 'loading' ? (
        <p role="status" className="font-mono text-sm text-fg-muted">
          Cargando tu misión activa…
        </p>
      ) : null}

      {run.status === 'error' ? (
        <div role="alert" className="flex flex-col items-start gap-3">
          <p className="text-sm text-danger">{run.loadError ?? 'No se pudo cargar la misión activa.'}</p>
          <Button variant="secondary" onClick={run.reload} className="px-3 py-2">
            Reintentar
          </Button>
        </div>
      ) : null}

      {run.status === 'empty' ? (
        <div className="flex flex-col items-start gap-3 rounded-md border border-dashed border-line bg-surface-sunken/60 p-5">
          <p className="text-fg">No tienes ninguna misión activa.</p>
          <p className="text-sm text-fg-muted">
            Elige una misión en el catálogo para empezarla. <Link to={ROUTES.misiones} className="text-accent underline underline-offset-4">Ver misiones</Link>
          </p>
        </div>
      ) : null}

      {run.status === 'ready' && attempt ? (
        <LabWorkspace
          terminalRef={insert.terminalRef}
          promptPath={run.promptPath}
          epoch={run.epoch}
          running={run.running}
          connection={run.connection}
          connectionError={run.connectionError}
          history={run.history}
          onExecute={run.execute}
          root={run.filesystem?.root ?? null}
          currentDirectory={run.currentDirectory}
          top={
            <MissionPanel
              attempt={attempt}
              validation={run.validation}
              validationError={run.validationError}
              onRetryValidation={run.validate}
              actionError={restartOpen || abandonOpen ? null : run.actionError}
              hintPending={run.hintPending}
              onRequestHint={(acceptAssistance) => void run.requestHint(acceptAssistance)}
              hintConfirmationRequired={run.hintConfirmationRequired}
              onDismissHintConfirmation={run.dismissHintConfirmation}
              onRequestRestart={() => {
                run.clearActionError()
                setRestartOpen(true)
              }}
              onRequestAbandon={() => {
                run.clearActionError()
                setAbandonOpen(true)
              }}
            />
          }
          info={
            <LabInfoPanel
              currentDirectory={run.currentDirectory}
              connection={run.connection}
              error={run.connectionError}
              personal={false}
              kindLabel="Entorno de misión"
              onRetry={() => void run.refreshAttempt()}
            />
          }
          tutor={tutor}
          tutorOpen={tutorOpen}
          tutorPanelId={tutorPanelId}
          tutorHeadingId={tutorHeadingId}
          onCloseTutor={closeTutor}
          insert={insert}
        />
      ) : null}

      <MissionConfirmDialog
        open={restartOpen}
        title="¿Reiniciar la misión?"
        icon={RotateCcw}
        confirmLabel="Sí, reiniciar"
        pendingLabel="Reiniciando…"
        description={
          <>
            Se borrarán los archivos y el historial de este entorno y los objetivos volverán a estar pendientes. Los
            contadores de tu intento se conservan. <span className="text-fg">No se da XP por reiniciar.</span>
          </>
        }
        pending={run.restartPending}
        error={run.actionError}
        onCancel={() => {
          run.clearActionError()
          setRestartOpen(false)
        }}
        onConfirm={() => void confirmRestart()}
      />

      <MissionConfirmDialog
        open={abandonOpen}
        title="¿Abandonar la misión?"
        icon={Ban}
        confirmLabel="Sí, abandonar"
        pendingLabel="Abandonando…"
        description={
          <>
            El intento terminará y su entorno se archivará. <span className="text-fg">Abandonar no da XP</span>, pero
            puedes volver a empezar la misión desde el catálogo.
          </>
        }
        pending={run.abandonPending}
        error={run.actionError}
        onCancel={() => {
          run.clearActionError()
          setAbandonOpen(false)
        }}
        onConfirm={() => void confirmAbandon()}
      />

      <MissionSummaryDialog
        summary={run.summary}
        missionTitle={attempt?.mission.title ?? ''}
        objectivesCompleted={attempt?.objectives_completed ?? 0}
        objectivesTotal={attempt?.objectives_total ?? 0}
        nextMissionTitle={nextAvailable?.title ?? null}
        nextPending={nextPending}
        nextError={nextError}
        onNext={() => void startNext()}
        onBack={() => navigate(ROUTES.misiones)}
        onClose={run.dismissSummary}
      />

      <CommandHelpDialog
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        commands={commands}
        status={commandsStatus}
        onRetry={openHelp}
      />
    </section>
  )
}
