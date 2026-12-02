import { LabExecuteError } from '../../hooks/useLabSession.ts'
import type { LabExecuteResponse } from '../../types/lab.ts'
import { LineEditor } from './lineEditor.ts'
import {
  LAB_COLORS,
  formatNotice,
  formatStderr,
  formatStdout,
  renderEditLine,
} from './terminalFormat.ts'

/** Lo mínimo que el controlador necesita de xterm (facilita los tests). */
export interface TerminalLike {
  write(data: string): void
  clear(): void
  readonly cols: number
}

/** Resultado de insertar un comando sugerido en la línea de la terminal. */
export type InsertLineResult = 'inserted' | 'needs_confirmation' | 'unavailable'

/** Resultado de pegar texto en el cursor (clic derecho). */
export type PasteResult = 'inserted' | 'unavailable' | 'empty'

export const WELCOME_MESSAGE =
  'Terminal simulada de RootQuest. Escribe help para ver los comandos disponibles.'

export interface LabTerminalControllerOptions {
  execute: (command: string) => Promise<LabExecuteResponse>
  onBusyChange?: (busy: boolean) => void
  maxLength?: number
}

/**
 * Une el editor de línea con xterm: pinta el prompt, envía las líneas al
 * backend (nunca ejecuta nada en local) y escribe la salida saneada.
 */
export class LabTerminalController {
  readonly editor: LineEditor
  private promptPath: string | null = null
  private promptVisible = false
  private cursorOffset = 0
  private busy = false
  private externalBusy = false
  private disposed = false
  private started = false
  private execute: (command: string) => Promise<LabExecuteResponse>
  private readonly onBusyChange: ((busy: boolean) => void) | undefined
  private readonly term: TerminalLike

  constructor(term: TerminalLike, options: LabTerminalControllerOptions) {
    this.term = term
    this.execute = options.execute
    this.onBusyChange = options.onBusyChange
    this.editor = new LineEditor(options.maxLength === undefined ? {} : { maxLength: options.maxLength })
  }

  get isStarted(): boolean {
    return this.started
  }

  get isBusy(): boolean {
    return this.busy || this.externalBusy
  }

  /** Puede aceptar entrada del usuario ahora mismo. */
  get acceptsInput(): boolean {
    return !this.disposed && this.promptVisible && !this.isBusy
  }

  setExecute(execute: (command: string) => Promise<LabExecuteResponse>): void {
    this.execute = execute
  }

  /** Bloqueo externo (p. ej. un reinicio en curso). */
  setExternalBusy(busy: boolean): void {
    this.externalBusy = busy
  }

  /** Actualiza el prompt sin repintar (se usa en el siguiente prompt). */
  setPromptPath(promptPath: string): void {
    this.promptPath = promptPath
  }

  /** Empieza de cero: limpia la pantalla, vacía la línea y muestra el prompt. */
  start(promptPath: string, welcome: boolean): void {
    if (this.disposed) return
    this.promptPath = promptPath
    this.editor.reset()
    this.clearScreen()
    if (welcome) this.term.write(formatNotice(WELCOME_MESSAGE, LAB_COLORS.muted))
    this.started = true
    this.showPrompt()
  }

  /** Escribe un aviso en su propia línea sin perder la línea en edición. */
  writeNotice(message: string, color: string = LAB_COLORS.danger): void {
    if (this.disposed) return
    const reopen = this.promptVisible
    this.closeLine()
    this.term.write(formatNotice(message, color))
    if (reopen) this.showPrompt()
  }

  /** Datos de xterm (`onData`). Devuelve `false` si la entrada se ignoró. */
  handleData(data: string): boolean {
    if (!this.acceptsInput) return false
    for (const action of this.editor.feed(data)) {
      switch (action.type) {
        case 'redraw':
          this.redraw()
          break
        case 'cancel':
          this.redraw(action.line, Array.from(action.line).length)
          this.term.write('^C\r\n')
          this.showPrompt()
          break
        case 'submit':
          this.redraw(action.line, Array.from(action.line).length)
          this.term.write('\r\n')
          this.promptVisible = false
          void this.run(action.line)
          return true
        case 'clear':
          void this.run('clear', { silent: true })
          return true
      }
    }
    return true
  }

  /** Sustituye la línea en edición (campo de texto táctil) y la repinta. */
  replaceLine(text: string): void {
    if (!this.acceptsInput) return
    this.editor.replace(text)
    this.redraw()
  }

  /**
   * Pega `text` en el cursor de la línea en edición (clic derecho). Usa el mismo
   * saneado que el pegado de teclado y NUNCA envía la línea.
   * - `unavailable`: hay un comando en curso o todavía no hay prompt.
   * - `empty`: tras sanear no queda texto, o la línea ya está llena (maxLength).
   */
  pasteText(text: string): PasteResult {
    if (!this.acceptsInput) return 'unavailable'
    if (!this.editor.paste(text)) return 'empty'
    this.redraw()
    return 'inserted'
  }

  /**
   * Coloca `text` en la línea en edición para que el usuario lo revise.
   * NUNCA lo envía: no llama a `run` ni simula Enter. `LineEditor.replace`
   * quita controles, ESC y saltos de línea, así que el texto no puede
   * ejecutarse por sí solo.
   * - `unavailable`: hay un comando en curso o todavía no hay prompt.
   * - `needs_confirmation`: ya hay una línea no vacía y `replace` no es `true`.
   */
  insertLine(text: string, { replace = false }: { replace?: boolean } = {}): InsertLineResult {
    if (!this.acceptsInput) return 'unavailable'
    if (!replace && this.editor.buffer.trim() !== '') return 'needs_confirmation'
    this.editor.replace(text)
    this.redraw()
    return 'inserted'
  }

  dispose(): void {
    this.disposed = true
  }

  private setBusy(busy: boolean): void {
    this.busy = busy
    this.onBusyChange?.(busy)
  }

  private clearScreen(): void {
    // Borra la línea del cursor (term.clear() la conserva como primera línea).
    this.term.write('\x1b[2K\r')
    this.term.clear()
    this.promptVisible = false
    this.cursorOffset = 0
  }

  private showPrompt(): void {
    if (this.disposed || this.promptPath === null) return
    this.promptVisible = true
    this.cursorOffset = 0
    this.redraw()
  }

  /** Lleva el cursor al final de la línea en edición y salta de línea. */
  private closeLine(): void {
    if (!this.promptVisible) return
    this.redraw(this.editor.buffer, this.editor.length)
    this.term.write('\r\n')
    this.promptVisible = false
  }

  private redraw(buffer: string = this.editor.buffer, cursor: number = this.editor.cursor): void {
    if (this.disposed || this.promptPath === null) return
    const rendered = renderEditLine(this.promptPath, buffer, cursor, this.cursorOffset, this.term.cols)
    this.term.write(rendered.sequence)
    this.cursorOffset = rendered.cursorOffset
  }

  private async run(line: string, { silent = false }: { silent?: boolean } = {}): Promise<void> {
    if (!silent && line.trim() === '') {
      this.showPrompt()
      return
    }

    this.setBusy(true)
    let renewed = false
    try {
      const result = await this.execute(line)
      if (this.disposed) return
      this.promptPath = result.prompt_path
      if (result.clear_terminal) {
        this.clearScreen()
      } else {
        const output = formatStdout(result.stdout) + formatStderr(result.stderr)
        if (output) {
          this.closeLine()
          this.term.write(output)
        }
      }
    } catch (error) {
      if (this.disposed) return
      if (error instanceof LabExecuteError && error.kind === 'session_renewed') {
        // El hook crea un entorno nuevo y la terminal se reinicia con `start`.
        renewed = true
      } else if (!(error instanceof LabExecuteError && error.kind === 'busy')) {
        const message = error instanceof Error ? error.message : 'Error desconocido.'
        this.closeLine()
        this.term.write(
          formatNotice(`rootquest: ${message} El comando no se ejecutó; usa «Reintentar conexión» y vuelve a probar.`),
        )
      }
    } finally {
      this.setBusy(false)
      if (!this.disposed && !renewed) {
        if (this.promptVisible) this.redraw()
        else this.showPrompt()
      }
    }
  }
}
