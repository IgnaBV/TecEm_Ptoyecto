import { FolderTree } from 'lucide-react'
import { useId, useState, type ReactNode, type RefObject } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { useMediaQuery } from '../../hooks/useMediaQuery.ts'
import type { LabConnection } from '../../hooks/useLabSession.ts'
import type { TutorApi } from '../../hooks/useTutor.ts'
import type { LabExecuteResponse, LabFsNode } from '../../types/lab.ts'
import { ReplaceLineDialog } from '../tutor/ReplaceLineDialog.tsx'
import { TutorPanel } from '../tutor/TutorPanel.tsx'
import { TutorSheet } from '../tutor/TutorSheet.tsx'
import { FileExplorer } from './FileExplorer.tsx'
import { LabTerminal, type LabTerminalHandle } from './LabTerminal.tsx'
import type { TerminalInsert } from './useTerminalInsert.ts'

/**
 * Breakpoint `xl` de Tailwind: a partir de aquí el tutor es una columna lateral.
 * Por debajo (incluido `lg`) el tutor se abre en la hoja a pantalla completa.
 */
export const XL_SCREEN_QUERY = '(min-width: 80rem)'

/**
 * Altura de la fila de paneles en escritorio: usa el alto del viewport, con mínimo y máximo.
 * Terminal, explorador y tutor comparten la misma altura.
 */
export const LAB_ROW_HEIGHT = 'lg:h-[clamp(34rem,calc(100dvh-14rem),52rem)]'

export interface LabWorkspaceProps {
  /** Referencia a la terminal, la usa `insert` para colocar comandos del tutor. */
  terminalRef: RefObject<LabTerminalHandle | null>
  promptPath: string | null
  epoch: number
  running: boolean
  connection: LabConnection
  connectionError: string | null
  history: readonly string[]
  onExecute: (command: string) => Promise<LabExecuteResponse>
  /** Árbol del explorador; `null` mientras carga. */
  root: LabFsNode | null
  currentDirectory: string | null
  /** Información bajo la terminal (directorio, conexión, aviso…). */
  info: ReactNode
  /** Bloque opcional encima de la fila de terminal, explorador y tutor. */
  top?: ReactNode
  tutor: TutorApi
  tutorOpen: boolean
  tutorPanelId: string
  tutorHeadingId: string
  onCloseTutor: () => void
  insert: TerminalInsert
}

/**
 * Disposición del laboratorio: terminal (principal), explorador y tutor.
 * - Escritorio: explorador a la izquierda; el tutor es una columna a la derecha desde xl.
 * - Móvil: la terminal primero; el explorador se despliega con «Archivos»; el tutor es una hoja.
 * Lo usan el laboratorio libre y el entorno de una misión (mismos controles y comportamiento).
 */
export function LabWorkspace({
  terminalRef,
  promptPath,
  epoch,
  running,
  connection,
  connectionError,
  history,
  onExecute,
  root,
  currentDirectory,
  info,
  top,
  tutor,
  tutorOpen,
  tutorPanelId,
  tutorHeadingId,
  onCloseTutor,
  insert,
}: LabWorkspaceProps) {
  const filesPanelId = useId()
  const isXl = useMediaQuery(XL_SCREEN_QUERY)
  const [filesOpen, setFilesOpen] = useState(false)
  // Con la columna del tutor en xl, el explorador sube encima de la fila de la terminal
  // y se despliega con el botón «Archivos» (igual que en móvil).
  const explorerAbove = tutorOpen && isXl

  return (
    <>
      {top}

      <div
        data-testid="lab-layout"
        className={`grid gap-4 ${
          explorerAbove
            ? 'xl:grid-cols-[minmax(0,1fr)_24rem] 2xl:grid-cols-[minmax(0,1fr)_26rem]'
            : 'lg:grid-cols-[15rem_minmax(0,1fr)] xl:grid-cols-[17rem_minmax(0,1fr)]'
        }`}
      >
        {/* Terminal: elemento principal (primero en móvil). */}
        <div className="flex min-w-0 flex-col gap-4 lg:order-2">
          <AppWindow
            title="terminal.exe"
            className={`flex h-[min(62dvh,34rem)] min-h-80 flex-col ${LAB_ROW_HEIGHT}`}
            bodyClassName="flex min-h-0 flex-1 flex-col"
          >
            <LabTerminal
              ref={terminalRef}
              className="flex-1"
              promptPath={promptPath}
              epoch={epoch}
              running={running}
              connection={connection}
              connectionError={connectionError}
              history={history}
              onExecute={onExecute}
            />
          </AppWindow>
          {info}
        </div>

        {/* Explorador: columna izquierda en escritorio, panel desplegable en móvil. */}
        <div className={explorerAbove ? 'order-1 col-span-full min-w-0' : 'min-w-0 lg:order-1'}>
          <Button
            variant="secondary"
            onClick={() => setFilesOpen((open) => !open)}
            aria-expanded={filesOpen}
            aria-controls={filesPanelId}
            className={`w-full justify-between px-3 py-2 ${explorerAbove ? '' : 'lg:hidden'}`}
          >
            <span className="inline-flex items-center gap-2">
              <FolderTree aria-hidden="true" className="size-4" />
              Archivos
            </span>
            <span className="font-mono text-xs text-fg-muted">{filesOpen ? 'ocultar' : 'mostrar'}</span>
          </Button>
          <div
            id={filesPanelId}
            data-testid="lab-files-panel"
            data-open={filesOpen ? 'true' : 'false'}
            className={
              explorerAbove
                ? filesOpen
                  ? 'mt-3 block'
                  : 'hidden'
                : `${filesOpen ? 'mt-3 block' : 'hidden'} lg:mt-0 lg:block`
            }
          >
            <AppWindow
              title="archivos"
              className={explorerAbove ? '' : LAB_ROW_HEIGHT}
              bodyClassName={
                explorerAbove
                  ? 'max-h-80 overflow-auto p-2'
                  : 'max-h-[34rem] overflow-auto p-2 lg:max-h-none lg:h-[calc(100%-2.25rem)]'
              }
            >
              <FileExplorer root={root} currentDirectory={currentDirectory} />
            </AppWindow>
          </div>
        </div>

        {/* Tutor: columna derecha solo desde xl (la terminal sigue siendo el elemento principal). */}
        {tutorOpen && isXl ? (
          <div id={tutorPanelId} data-testid="tutor-panel" className="min-w-0 lg:order-3">
            <AppWindow
              title="tutor.exe"
              labelledBy={tutorHeadingId}
              className={`flex flex-col ${LAB_ROW_HEIGHT}`}
              bodyClassName="min-h-0 flex-1"
            >
              <TutorPanel
                tutor={tutor}
                headingId={tutorHeadingId}
                onInsert={insert.insertCommand}
                insertNotice={insert.insertNotice}
                onDismissInsertNotice={insert.dismissInsertNotice}
              />
            </AppWindow>
          </div>
        ) : null}
      </div>

      {/* Tutor en pantallas pequeñas: hoja a pantalla completa que se cierra para volver a escribir. */}
      {tutorOpen && !isXl ? (
        <TutorSheet
          id={tutorPanelId}
          labelledBy={tutorHeadingId}
          onClose={onCloseTutor}
          suspended={insert.pendingInsert !== null}
        >
          <TutorPanel
            tutor={tutor}
            headingId={tutorHeadingId}
            onInsert={insert.insertCommand}
            insertNotice={insert.insertNotice}
            onDismissInsertNotice={insert.dismissInsertNotice}
            onClose={onCloseTutor}
          />
        </TutorSheet>
      ) : null}

      <ReplaceLineDialog
        command={insert.pendingInsert?.command ?? null}
        currentLine={insert.pendingInsert?.currentLine ?? ''}
        onCancel={insert.cancelReplace}
        onConfirm={insert.confirmReplace}
      />
    </>
  )
}
