import { FitAddon } from '@xterm/addon-fit'
import { Terminal } from '@xterm/xterm'
import '@xterm/xterm/css/xterm.css'
import { CornerDownLeft } from 'lucide-react'
import {
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type Ref,
} from 'react'
import { Button } from '../../components/ui/Button.tsx'
import { StatusIndicator } from '../../components/ui/StatusIndicator.tsx'
import type { LabConnection } from '../../hooks/useLabSession.ts'
import { useMediaQuery } from '../../hooks/useMediaQuery.ts'
import type { LabExecuteResponse } from '../../types/lab.ts'
import { getLastCopied } from './copyBuffer.ts'
import { LabTerminalController, type InsertLineResult } from './terminalController.ts'
import { LAB_COLORS } from './terminalFormat.ts'

export interface LabTerminalProps {
  /** `prompt_path` actual del backend; `null` mientras no hay sesión. */
  promptPath: string | null
  /** Cambia cuando la terminal debe empezar de cero (sesión nueva o reinicio). */
  epoch: number
  /** Hay una petición en curso (ejecución o reinicio). */
  running: boolean
  connection: LabConnection
  connectionError: string | null
  /** Historial previo del backend (del más antiguo al más reciente) para ↑/↓. */
  history: readonly string[]
  onExecute: (command: string) => Promise<LabExecuteResponse>
  className?: string
  /** API imperativa para insertar comandos sugeridos (p. ej. por el tutor). */
  ref?: Ref<LabTerminalHandle>
}

/** Lo que la página puede hacer con la terminal desde fuera. Nunca ejecuta. */
export interface LabTerminalHandle {
  /**
   * Escribe `text` en la línea en edición (saneado) y enfoca la terminal.
   * No lo ejecuta: el usuario lo revisa y pulsa Enter si quiere.
   */
  insertCommand: (text: string, options?: { replace?: boolean }) => InsertLineResult
  /** Línea que el usuario está escribiendo ahora mismo. */
  currentLine: () => string
  focus: () => void
}

const COARSE_POINTER = '(pointer: coarse)'

/** Terminal xterm del laboratorio. Todo lo que escribe pasa por `sanitize`. */
export function LabTerminal({
  promptPath,
  epoch,
  running,
  connection,
  connectionError,
  history,
  onExecute,
  className = '',
  ref,
}: LabTerminalProps) {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const controllerRef = useRef<LabTerminalController | null>(null)
  const termRef = useRef<Terminal | null>(null)
  const onExecuteRef = useRef(onExecute)
  const [busy, setBusy] = useState(false)
  const [touchValue, setTouchValue] = useState('')
  const coarsePointer = useMediaQuery(COARSE_POINTER)
  const inputId = useId()

  const connectionRef = useRef(connection)

  useEffect(() => {
    onExecuteRef.current = onExecute
  }, [onExecute])

  useEffect(() => {
    connectionRef.current = connection
  }, [connection])

  useImperativeHandle(
    ref,
    () => ({
      insertCommand: (text, options = {}) => {
        const controller = controllerRef.current
        if (!controller || connectionRef.current !== 'online') return 'unavailable'
        const result = controller.insertLine(text, options.replace === undefined ? {} : { replace: options.replace })
        if (result === 'inserted') {
          setTouchValue(controller.editor.buffer)
          termRef.current?.focus()
        }
        return result
      },
      currentLine: () => controllerRef.current?.editor.buffer ?? '',
      focus: () => termRef.current?.focus(),
    }),
    [],
  )

  // Crea la terminal una sola vez y la destruye al desmontar.
  useEffect(() => {
    const host = hostRef.current
    if (!host) return undefined

    const term = new Terminal({
      cursorBlink: true,
      fontFamily: "'JetBrains Mono Variable', ui-monospace, 'Cascadia Code', Menlo, Consolas, monospace",
      fontSize: 14,
      lineHeight: 1.25,
      scrollback: 1000,
      theme: {
        background: LAB_COLORS.background,
        foreground: LAB_COLORS.foreground,
        cursor: LAB_COLORS.accent,
        cursorAccent: LAB_COLORS.background,
        selectionBackground: 'rgba(204, 148, 123, 0.3)',
        black: LAB_COLORS.background,
        red: LAB_COLORS.danger,
        green: LAB_COLORS.prompt,
        yellow: LAB_COLORS.warning,
        white: LAB_COLORS.foreground,
        brightBlack: LAB_COLORS.muted,
      },
    })
    const fitAddon = new FitAddon()
    term.loadAddon(fitAddon)
    term.open(host)

    const fit = () => {
      try {
        fitAddon.fit()
      } catch {
        // Contenedor oculto o sin tamaño todavía: se reintentará en el próximo resize.
      }
    }
    fit()

    const controller = new LabTerminalController(term, {
      execute: (command) => onExecuteRef.current(command),
      onBusyChange: setBusy,
    })
    controllerRef.current = controller
    termRef.current = term

    const dataListener = term.onData((data) => {
      controller.handleData(data)
    })

    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(() => fit()) : null
    observer?.observe(host)

    let cancelled = false
    void document.fonts?.ready.then(() => {
      if (!cancelled) fit()
    })

    return () => {
      cancelled = true
      observer?.disconnect()
      dataListener.dispose()
      controller.dispose()
      fitAddon.dispose()
      term.dispose()
      controllerRef.current = null
      termRef.current = null
    }
  }, [])

  // Mensajes de conexión mientras todavía no hay prompt.
  useEffect(() => {
    const controller = controllerRef.current
    if (!controller || controller.isStarted) return
    if (connection === 'connecting') {
      controller.writeNotice('Conectando con el laboratorio…', LAB_COLORS.muted)
    } else if (connection === 'offline') {
      controller.writeNotice(
        `No se pudo conectar con el laboratorio${connectionError ? `: ${connectionError}` : '.'} Pulsa «Reintentar conexión».`,
      )
    }
  }, [connection, connectionError])

  // Sesión nueva o reinicio: pantalla limpia y prompt nuevo.
  const startedEpochRef = useRef(0)
  useEffect(() => {
    const controller = controllerRef.current
    if (!controller || epoch === 0 || promptPath === null) return
    if (startedEpochRef.current === epoch && controller.isStarted) return
    const welcome = !controller.isStarted
    startedEpochRef.current = epoch
    controller.start(promptPath, welcome)
    setTouchValue('')
    // Solo al cambiar de época: los cambios normales de prompt los aplica el controlador.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [epoch])

  useEffect(() => {
    if (promptPath !== null) controllerRef.current?.setPromptPath(promptPath)
  }, [promptPath])

  useEffect(() => {
    controllerRef.current?.setExternalBusy(running)
  }, [running])

  // Historial del backend para ↑/↓ (solo si todavía no hay historial local).
  useEffect(() => {
    const editor = controllerRef.current?.editor
    if (editor && editor.history.length === 0 && history.length > 0) editor.seedHistory(history)
  }, [history])

  /**
   * Clic derecho: pega en el cursor. Prioridad: el portapapeles del sistema; si el
   * navegador no lo deja leer, el último comando copiado desde el tutor. Nunca
   * ejecuta: el texto se sanea igual que el pegado con teclado y el usuario pulsa
   * Enter si quiere.
   */
  const pasteFromClipboard = async () => {
    const controller = controllerRef.current
    if (!controller?.acceptsInput || connectionRef.current !== 'online') return
    let clipboardText: string | null = null
    try {
      if (!navigator.clipboard?.readText) throw new Error('Portapapeles no disponible')
      clipboardText = await navigator.clipboard.readText()
    } catch {
      clipboardText = null
    }
    // Entre la petición y la respuesta la terminal pudo quedarse ocupada.
    if (controllerRef.current !== controller || !controller.acceptsInput) return
    const text = clipboardText !== null && clipboardText.trim() !== '' ? clipboardText : getLastCopied()
    if (text.trim() === '') {
      controller.writeNotice('No se pudo leer el portapapeles; usa Ctrl+V')
      return
    }
    if (controller.pasteText(text) === 'inserted') {
      setTouchValue(controller.editor.buffer)
      termRef.current?.focus()
    }
  }

  const blocked = busy || running
  const ready = promptPath !== null && connection !== 'connecting'

  const submitTouch = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const controller = controllerRef.current
    if (!controller?.acceptsInput) return
    controller.replaceLine(touchValue)
    if (controller.handleData('\r')) setTouchValue('')
  }

  const onTouchKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    const controller = controllerRef.current
    if (!controller?.acceptsInput) return
    const sequence = event.key === 'ArrowUp' ? '\x1b[A' : event.key === 'ArrowDown' ? '\x1b[B' : null
    if (!sequence) return
    event.preventDefault()
    controller.replaceLine(touchValue)
    controller.handleData(sequence)
    setTouchValue(controller.editor.buffer)
  }

  return (
    <div className={`flex min-h-0 flex-col ${className}`}>
      <div
        role="group"
        aria-label="Terminal del laboratorio"
        aria-busy={blocked}
        data-testid="lab-terminal"
        className="relative min-h-0 flex-1 bg-surface-sunken"
        onClick={() => termRef.current?.focus()}
        onContextMenu={(event) => {
          event.preventDefault()
          void pasteFromClipboard()
        }}
      >
        {/* El padding va en el envoltorio: FitAddon mide el contenedor directo de xterm. */}
        <div className="absolute inset-0 py-2 pl-3 pr-1">
          <div ref={hostRef} className="h-full w-full" />
        </div>
      </div>

      <div className="flex min-h-9 items-center justify-between gap-3 border-t border-line bg-surface-raised px-3 py-1.5">
        <div role="status" aria-live="polite" data-testid="lab-running">
          {blocked ? (
            <StatusIndicator compact tone="warning" label="Ejecutando…" pulse />
          ) : (
            <span className="font-mono text-xs text-fg-muted">{ready ? 'Listo' : 'Esperando conexión'}</span>
          )}
        </div>
        <p className="hidden font-mono text-[11px] text-fg-muted sm:block">
          ↑/↓ historial · Ctrl+C cancela · Ctrl+L limpia
        </p>
      </div>

      {coarsePointer ? (
        <form
          onSubmit={submitTouch}
          className="flex items-center gap-2 border-t border-line bg-surface-raised p-2"
          data-testid="lab-touch-input"
        >
          <label htmlFor={inputId} className="sr-only">
            Comando
          </label>
          <input
            id={inputId}
            type="text"
            value={touchValue}
            onChange={(event) => {
              setTouchValue(event.target.value)
              controllerRef.current?.replaceLine(event.target.value)
            }}
            onKeyDown={onTouchKeyDown}
            autoCapitalize="none"
            autoCorrect="off"
            autoComplete="off"
            spellCheck={false}
            enterKeyHint="send"
            maxLength={500}
            placeholder="Escribe un comando"
            className="min-w-0 flex-1 rounded-md border border-line bg-surface-sunken px-3 py-2 font-mono text-sm text-fg placeholder:text-fg-muted"
          />
          <Button type="submit" disabled={blocked || !ready} className="px-3 py-2">
            <CornerDownLeft aria-hidden="true" className="size-4" />
            Ejecutar
          </Button>
        </form>
      ) : null}
    </div>
  )
}
