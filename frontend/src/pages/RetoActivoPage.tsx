import { ArrowLeft, Ban, BookOpen, MessageSquareText, Sparkles, Swords, Trophy } from 'lucide-react'
import { useCallback, useId, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { classPath, editChallengePath } from '../config/navigation.ts'
import { ChallengePanel } from '../features/classroom/ChallengePanel.tsx'
import { CommandHelpDialog } from '../features/lab/CommandHelpDialog.tsx'
import { LabDialog } from '../features/lab/LabDialog.tsx'
import { LabInfoPanel } from '../features/lab/LabInfoPanel.tsx'
import { LabWorkspace, XL_SCREEN_QUERY } from '../features/lab/LabWorkspace.tsx'
import { useTerminalInsert } from '../features/lab/useTerminalInsert.ts'
import { MissionConfirmDialog } from '../features/missions/MissionConfirmDialog.tsx'
import { useChallengeAttempt } from '../hooks/useChallengeAttempt.ts'
import type { LabCommandsStatus } from '../hooks/useLabSession.ts'
import { useMediaQuery } from '../hooks/useMediaQuery.ts'
import { useTutor } from '../hooks/useTutor.ts'
import { getCommands } from '../services/labService.ts'
import type { LabCommandInfo } from '../types/lab.ts'

const ENDED_TEXT = {
  completed: 'Reto completado. Este entorno ya está cerrado.',
  abandoned: 'Abandonaste este intento.',
  expired: 'Se agotó el tiempo de este intento.',
} as const

/** Reto de clase en curso: terminal del entorno del reto, explorador, tutor (si el docente lo permite) y objetivos. */
export function RetoActivoPage() {
  const titleId = useId()
  const descriptionId = useId()
  const navigate = useNavigate()
  const { classId = '', attemptId = '' } = useParams()
  const run = useChallengeAttempt(attemptId)
  const [tutorOpen, setTutorOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [abandonOpen, setAbandonOpen] = useState(false)
  const [abandonPending, setAbandonPending] = useState(false)
  const [commands, setCommands] = useState<readonly LabCommandInfo[] | null>(null)
  const [commandsStatus, setCommandsStatus] = useState<LabCommandsStatus>('idle')
  const tutorPanelId = useId()
  const tutorHeadingId = useId()
  const isXl = useMediaQuery(XL_SCREEN_QUERY)

  const attempt = run.attempt
  const tutorAllowed = attempt !== null && attempt.tutor !== 'off' && attempt.status === 'active'

  const closeTutor = useCallback(() => setTutorOpen(false), [])
  const closeTutorIfNarrow = useCallback(() => {
    if (!isXl) setTutorOpen(false)
  }, [isXl])
  const insert = useTerminalInsert(closeTutorIfNarrow)

  const tutor = useTutor({
    // Con el tutor desactivado no se consulta nunca (el backend respondería 403).
    sessionId: tutorAllowed ? (attempt?.lab_session_id ?? null) : null,
    epoch: run.epoch,
    connection: run.connection,
    open: tutorOpen && tutorAllowed,
    historyLength: run.history.length,
    getCredentials: run.getCredentials,
    onSessionInvalid: () => void run.refreshAttempt(),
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

  const confirmAbandon = async () => {
    setAbandonPending(true)
    const ok = await run.abandon()
    setAbandonPending(false)
    if (ok) setAbandonOpen(false)
  }

  const backTo = attempt?.is_preview ? editChallengePath(classId, attempt.challenge_id) : classPath(classId)
  const award = run.award

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <PageHeader
          titleId={titleId}
          kicker={attempt?.is_preview ? '// vista previa del reto' : '// reto de clase'}
          title={attempt?.title ?? 'Reto'}
          description={attempt?.description || 'Resuelve los objetivos en tu entorno del reto.'}
          icon={Swords}
        />
        <div className="flex shrink-0 flex-wrap gap-2">
          {tutorAllowed ? (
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
          ) : null}
          <Button variant="secondary" onClick={openHelp} className="px-3 py-2">
            <BookOpen aria-hidden="true" className="size-4" />
            Comandos
          </Button>
          <Button variant="secondary" to={backTo} className="px-3 py-2">
            <ArrowLeft aria-hidden="true" className="size-4" />
            {attempt?.is_preview ? 'Constructor' : 'Clase'}
          </Button>
        </div>
      </div>

      {run.status === 'loading' ? (
        <p role="status" className="font-mono text-sm text-fg-muted">
          Preparando tu entorno del reto…
        </p>
      ) : null}

      {run.status === 'error' ? (
        <Callout
          tone="danger"
          title="No se pudo abrir el reto"
          action={
            <Button variant="secondary" size="sm" onClick={run.reload}>
              Reintentar
            </Button>
          }
        >
          {run.loadError}
        </Callout>
      ) : null}

      {run.status === 'ready' && attempt && attempt.status !== 'active' && !run.completedNow ? (
        <Callout
          tone={attempt.status === 'completed' ? 'success' : 'warning'}
          title={ENDED_TEXT[attempt.status]}
          action={
            <Button variant="secondary" size="sm" to={backTo}>
              Volver
            </Button>
          }
        >
          {attempt.status === 'completed' && !attempt.is_preview
            ? `Puntos obtenidos en este intento: ${attempt.points_awarded}.`
            : 'Puedes volver a la clase para empezar otro intento si quedan disponibles.'}
        </Callout>
      ) : null}

      {run.status === 'ready' && attempt ? (
        attempt.status === 'active' ? (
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
              <ChallengePanel
                attempt={attempt}
                validating={run.validating}
                actionError={abandonOpen ? null : run.actionError}
                hintPending={run.hintPending}
                onRequestHint={() => void run.requestHint()}
                onValidate={() => void run.validate()}
                onRequestAbandon={() => setAbandonOpen(true)}
              />
            }
            info={
              <LabInfoPanel
                currentDirectory={run.currentDirectory}
                connection={run.connection}
                error={run.connectionError}
                personal={false}
                kindLabel="Entorno del reto"
                onRetry={() => void run.refreshAttempt()}
              />
            }
            tutor={tutor}
            tutorOpen={tutorOpen && tutorAllowed}
            tutorPanelId={tutorPanelId}
            tutorHeadingId={tutorHeadingId}
            onCloseTutor={closeTutor}
            insert={insert}
          />
        ) : (
          <ChallengePanel
            attempt={attempt}
            validating={false}
            actionError={null}
            hintPending={false}
            onRequestHint={() => undefined}
            onValidate={() => undefined}
            onRequestAbandon={() => undefined}
          />
        )
      ) : null}

      <MissionConfirmDialog
        open={abandonOpen}
        title="¿Abandonar el reto?"
        icon={Ban}
        confirmLabel="Sí, abandonar"
        pendingLabel="Abandonando…"
        description="El intento terminará y su entorno se cerrará. Si el reto limita los intentos, este cuenta como usado."
        pending={abandonPending}
        error={run.actionError}
        onCancel={() => setAbandonOpen(false)}
        onConfirm={() => void confirmAbandon()}
      />

      <LabDialog
        open={run.completedNow}
        title="¡Reto completado!"
        process="resultado.log"
        onClose={run.dismissCompletion}
        describedBy={descriptionId}
        footer={
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="secondary" onClick={run.dismissCompletion}>
              Cerrar
            </Button>
            <Button onClick={() => navigate(backTo)}>
              {attempt?.is_preview ? 'Volver al constructor' : 'Volver a la clase'}
            </Button>
          </div>
        }
      >
        <div id={descriptionId} className="flex flex-col gap-3 text-sm">
          {attempt?.is_preview ? (
            <p className="text-fg">La vista previa funciona: todos los objetivos se pueden cumplir. No se otorgan puntos.</p>
          ) : award && award.first_completion ? (
            <>
              <p className="flex items-center gap-2 text-fg">
                <Trophy aria-hidden="true" className="size-4 text-warning" />
                Has ganado <span className="font-mono text-lg text-accent">{award.total}</span> puntos de clase.
              </p>
              <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 font-mono text-xs">
                <dt className="text-fg-muted">Puntos base</dt>
                <dd className="text-right text-fg">{award.base_points}</dd>
                <dt className="text-fg-muted">Bono de autonomía</dt>
                <dd className="text-right text-fg">{award.autonomy_points}</dd>
                {award.adaptive_status !== null ? (
                  <>
                    <dt className="flex items-center gap-1 text-fg-muted">
                      <Sparkles aria-hidden="true" className="size-3" />
                      Bono adaptativo (experimental)
                    </dt>
                    <dd className="text-right text-fg">{award.adaptive_points}</dd>
                  </>
                ) : null}
              </dl>
            </>
          ) : (
            <p className="text-fg">Ya habías completado este reto: esta vez es práctica y no suma puntos.</p>
          )}
        </div>
      </LabDialog>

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
