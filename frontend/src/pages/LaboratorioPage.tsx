import { BookOpen, MessageSquareText, RotateCcw, Terminal, X } from 'lucide-react'
import { useCallback, useId, useState } from 'react'
import { Button } from '../components/ui/Button.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { CommandHelpDialog } from '../features/lab/CommandHelpDialog.tsx'
import { LabAccountNotice, LabConflictDialog } from '../features/lab/LabAccountNotice.tsx'
import { LabInfoPanel } from '../features/lab/LabInfoPanel.tsx'
import { LabWorkspace, XL_SCREEN_QUERY } from '../features/lab/LabWorkspace.tsx'
import { ResetConfirmDialog } from '../features/lab/ResetConfirmDialog.tsx'
import { useTerminalInsert } from '../features/lab/useTerminalInsert.ts'
import { useLabSession } from '../hooks/useLabSession.ts'
import { useMediaQuery } from '../hooks/useMediaQuery.ts'
import { useTutor } from '../hooks/useTutor.ts'

export { INSERT_UNAVAILABLE_NOTICE } from '../features/lab/useTerminalInsert.ts'
export { XL_SCREEN_QUERY } from '../features/lab/LabWorkspace.tsx'

export function LaboratorioPage() {
  const titleId = useId()
  const lab = useLabSession()
  const [helpOpen, setHelpOpen] = useState(false)
  const [resetOpen, setResetOpen] = useState(false)
  const [tutorOpen, setTutorOpen] = useState(false)
  const tutorPanelId = useId()
  const tutorHeadingId = useId()
  const isXl = useMediaQuery(XL_SCREEN_QUERY)
  const { loadCommands, reset } = lab

  const tutor = useTutor({
    sessionId: lab.session?.sessionId ?? null,
    epoch: lab.epoch,
    connection: lab.connection,
    open: tutorOpen,
    historyLength: lab.history.length,
    getCredentials: lab.getCredentials,
    onSessionInvalid: lab.retry,
  })

  const closeTutor = useCallback(() => setTutorOpen(false), [])

  /** Tras insertar: en pantallas pequeñas se cierra la hoja para volver a la terminal. */
  const closeTutorIfNarrow = useCallback(() => {
    if (!isXl) setTutorOpen(false)
  }, [isXl])

  // El tutor nunca ejecuta: solo coloca el comando en la línea para que el usuario lo revise.
  const insert = useTerminalInsert(closeTutorIfNarrow)

  const openHelp = useCallback(() => {
    loadCommands()
    setHelpOpen(true)
  }, [loadCommands])

  const confirmReset = useCallback(async () => {
    await reset()
    setResetOpen(false)
  }, [reset])

  const connected = lab.session !== null && lab.connection === 'online'

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <PageHeader
          titleId={titleId}
          kicker="// laboratorio · terminal simulada"
          title="Laboratorio"
          description="Practica comandos de Linux en un sistema de archivos virtual. Lo que hagas aquí solo existe en tu entorno de práctica."
          icon={Terminal}
        />
        <div className="flex shrink-0 flex-wrap gap-2">
          <Button
            variant={tutorOpen ? 'primary' : 'secondary'}
            onClick={() => setTutorOpen((open) => !open)}
            aria-expanded={tutorOpen}
            aria-controls={tutorPanelId}
            className="px-3 py-2"
          >
            <MessageSquareText aria-hidden="true" className="size-4" />
            Tutor
          </Button>
          <Button variant="secondary" onClick={openHelp} className="px-3 py-2">
            <BookOpen aria-hidden="true" className="size-4" />
            Comandos
          </Button>
          <Button variant="secondary" onClick={() => setResetOpen(true)} disabled={!connected} className="px-3 py-2">
            <RotateCcw aria-hidden="true" className="size-4" />
            Reiniciar entorno
          </Button>
        </div>
      </div>

      {lab.notice ? (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-md border border-accent/40 bg-accent-soft px-4 py-3 text-sm text-fg"
        >
          <p>{lab.notice}</p>
          <button
            type="button"
            onClick={lab.dismissNotice}
            aria-label="Cerrar aviso"
            className="rounded-sm p-0.5 text-fg-muted hover:text-fg"
          >
            <X aria-hidden="true" className="size-4" />
          </button>
        </div>
      ) : null}

      <LabAccountNotice
        prompt={lab.linkPrompt}
        error={lab.linkError}
        linking={lab.linking}
        onLink={lab.linkGuestLab}
        onStartPersonal={lab.startPersonalLab}
        onDismiss={lab.dismissLinkPrompt}
      />

      <LabWorkspace
        terminalRef={insert.terminalRef}
        promptPath={lab.session?.promptPath ?? null}
        epoch={lab.epoch}
        running={lab.running}
        connection={lab.connection}
        connectionError={lab.error}
        history={lab.history}
        onExecute={lab.execute}
        root={lab.filesystem?.root ?? null}
        currentDirectory={lab.session?.currentDirectory ?? null}
        info={
          <LabInfoPanel
            currentDirectory={lab.session?.currentDirectory ?? null}
            connection={lab.connection}
            error={lab.error}
            personal={lab.personal}
            onRetry={lab.retry}
          />
        }
        tutor={tutor}
        tutorOpen={tutorOpen}
        tutorPanelId={tutorPanelId}
        tutorHeadingId={tutorHeadingId}
        onCloseTutor={closeTutor}
        insert={insert}
      />

      <CommandHelpDialog
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        commands={lab.commands}
        status={lab.commandsStatus}
        onRetry={loadCommands}
      />
      <ResetConfirmDialog open={resetOpen} onCancel={() => setResetOpen(false)} onConfirm={confirmReset} />
      <LabConflictDialog
        open={lab.conflictOpen}
        linking={lab.linking}
        onKeep={lab.keepPersonalLab}
        onReplace={lab.replaceAndLinkGuestLab}
      />
    </section>
  )
}
