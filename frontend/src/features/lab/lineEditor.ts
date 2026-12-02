/**
 * Editor de línea de la terminal del laboratorio.
 *
 * Lógica pura y testeable (sin xterm): recibe los datos de `onData` de la
 * terminal y devuelve acciones que el componente se encarga de pintar.
 * Nunca ejecuta nada por sí mismo: solo decide qué línea se envía.
 */

export type LineEditorAction =
  /** Enter: la línea se envía (el editor ya se ha vaciado). */
  | { type: 'submit'; line: string }
  /** Hay que repintar la línea actual (buffer y cursor). */
  | { type: 'redraw' }
  /** Ctrl+L: limpiar la pantalla (ejecutar `clear`) conservando la línea. */
  | { type: 'clear' }
  /** Ctrl+C: la línea se descarta (el editor ya se ha vaciado). */
  | { type: 'cancel'; line: string }

export interface LineEditorOptions {
  /** Longitud máxima de la línea (LAB_MAX_COMMAND_LENGTH). */
  maxLength?: number
  /** Entradas que se conservan en el historial local. */
  maxHistory?: number
  /** Historial inicial, del más antiguo al más reciente. */
  history?: readonly string[]
}

export const DEFAULT_MAX_LENGTH = 500
export const DEFAULT_MAX_HISTORY = 200

type Key =
  | 'enter'
  | 'backspace'
  | 'delete'
  | 'left'
  | 'right'
  | 'up'
  | 'down'
  | 'home'
  | 'end'
  | 'interrupt'
  | 'clear'

const KEYS: Readonly<Record<string, Key>> = {
  '\r': 'enter',
  '\n': 'enter',
  '\x7f': 'backspace',
  '\b': 'backspace',
  '\x1b[3~': 'delete',
  '\x1b[D': 'left',
  '\x1bOD': 'left',
  '\x1b[C': 'right',
  '\x1bOC': 'right',
  '\x1b[A': 'up',
  '\x1bOA': 'up',
  '\x1b[B': 'down',
  '\x1bOB': 'down',
  '\x1b[H': 'home',
  '\x1bOH': 'home',
  '\x1b[1~': 'home',
  '\x1b[7~': 'home',
  '\x01': 'home', // Ctrl+A
  '\x1b[F': 'end',
  '\x1bOF': 'end',
  '\x1b[4~': 'end',
  '\x1b[8~': 'end',
  '\x05': 'end', // Ctrl+E
  '\x03': 'interrupt', // Ctrl+C
  '\x0c': 'clear', // Ctrl+L
}

// ESC [ params intermedios final | ESC O x | ESC x | ESC suelto
// oxlint-disable-next-line no-control-regex
const ESCAPE_TOKEN = /^\u001b(?:\[[0-?]*[ -/]*[@-~]|O[\s\S]|[\s\S])?/

/**
 * Divide los datos recibidos en "teclas": secuencias de escape completas,
 * `\r\n` como una sola unidad, y caracteres sueltos (por puntos de código).
 */
export function tokenizeInput(data: string): string[] {
  const tokens: string[] = []
  let index = 0
  while (index < data.length) {
    const rest = data.slice(index)
    if (rest.startsWith('\x1b')) {
      const match = ESCAPE_TOKEN.exec(rest)
      const token = match?.[0] ?? '\x1b'
      tokens.push(token)
      index += token.length
    } else if (rest.startsWith('\r\n')) {
      tokens.push('\r\n')
      index += 2
    } else {
      const char = String.fromCodePoint(rest.codePointAt(0) ?? 0)
      tokens.push(char)
      index += char.length
    }
  }
  return tokens
}

function isControl(char: string): boolean {
  const code = char.codePointAt(0) ?? 0
  return code < 0x20 || (code >= 0x7f && code <= 0x9f)
}

/** Texto pegado → línea única: saltos y tabuladores como espacios, sin controles ni ESC. */
function pastedText(tokens: readonly string[]): string {
  let text = ''
  for (const token of tokens) {
    if (token.startsWith('\x1b')) continue
    if (token === '\r\n' || token === '\r' || token === '\n' || token === '\t') {
      text += ' '
    } else if (!isControl(token)) {
      text += token
    }
  }
  return text
}

export class LineEditor {
  private chars: string[] = []
  private position = 0
  private entries: string[]
  /** Índice en el historial mientras se navega con ↑/↓; `null` = editando el borrador. */
  private historyIndex: number | null = null
  private draft: string[] = []
  private readonly maxLength: number
  private readonly maxHistory: number

  constructor(options: LineEditorOptions = {}) {
    this.maxLength = options.maxLength ?? DEFAULT_MAX_LENGTH
    this.maxHistory = options.maxHistory ?? DEFAULT_MAX_HISTORY
    this.entries = [...(options.history ?? [])].slice(-this.maxHistory)
  }

  /** Línea actual. */
  get buffer(): string {
    return this.chars.join('')
  }

  /** Posición del cursor, en caracteres (puntos de código) desde el inicio de la línea. */
  get cursor(): number {
    return this.position
  }

  /** Longitud de la línea en caracteres. */
  get length(): number {
    return this.chars.length
  }

  /** Historial local, del más antiguo al más reciente. */
  get history(): readonly string[] {
    return this.entries
  }

  /** Procesa los datos de `onData` y devuelve las acciones a pintar. */
  feed(data: string): LineEditorAction[] {
    const tokens = tokenizeInput(data)
    if (tokens.length === 0) return []

    // Varios "caracteres" a la vez = pegado (o IME): se inserta sin ejecutar nunca.
    // `\r\n` solo llega pegado (Enter envía `\r`).
    const isPaste =
      (tokens.length > 1 && tokens.some((token) => !token.startsWith('\x1b'))) || tokens[0] === '\r\n'
    if (isPaste) {
      return this.insert(pastedText(tokens)) ? [{ type: 'redraw' }] : []
    }

    const actions: LineEditorAction[] = []
    for (const token of tokens) {
      const action = this.handleToken(token)
      if (!action) continue
      const last = actions.at(-1)
      if (action.type === 'redraw' && last?.type === 'redraw') continue
      actions.push(action)
    }
    return actions
  }

  /** Sustituye la línea completa (p. ej. desde el campo de texto táctil). Cursor al final. */
  replace(text: string): void {
    this.chars = []
    this.position = 0
    this.insert(pastedText(tokenizeInput(text)))
  }

  /**
   * Inserta texto pegado en la posición del cursor, saneado igual que el pegado de
   * `feed` (saltos y tabuladores como espacios, sin controles ni ESC). Nunca
   * envía la línea, aunque el texto contenga saltos. Devuelve `false` si no cabe nada.
   */
  paste(text: string): boolean {
    return this.insert(pastedText(tokenizeInput(text)))
  }

  /** Vacía la línea y sale de la navegación por el historial. */
  reset(): void {
    this.chars = []
    this.position = 0
    this.historyIndex = null
    this.draft = []
  }

  /** Añade entradas antiguas (p. ej. del backend) antes de las locales. */
  seedHistory(older: readonly string[]): void {
    const merged = [...older.filter((entry) => entry.trim() !== ''), ...this.entries]
    this.entries = merged.slice(-this.maxHistory)
    this.historyIndex = null
  }

  /** Simula Enter: devuelve la línea enviada y la registra en el historial. */
  submit(): string {
    const line = this.buffer
    this.record(line)
    this.reset()
    return line
  }

  private record(line: string): void {
    if (line.trim() === '' || this.entries.at(-1) === line) return
    this.entries.push(line)
    if (this.entries.length > this.maxHistory) this.entries.shift()
  }

  private insert(text: string): boolean {
    const room = this.maxLength - this.chars.length
    if (room <= 0 || text.length === 0) return false
    const chars = Array.from(text).slice(0, room)
    this.chars.splice(this.position, 0, ...chars)
    this.position += chars.length
    return true
  }

  private load(chars: readonly string[]): void {
    this.chars = [...chars]
    this.position = this.chars.length
  }

  private handleToken(token: string): LineEditorAction | null {
    const key = KEYS[token]
    if (key === undefined) {
      // Secuencias ESC desconocidas y controles no soportados se ignoran.
      if (token.startsWith('\x1b') || isControl(token)) return null
      return this.insert(token) ? { type: 'redraw' } : null
    }

    switch (key) {
      case 'enter':
        return { type: 'submit', line: this.submit() }
      case 'interrupt': {
        const line = this.buffer
        this.reset()
        return { type: 'cancel', line }
      }
      case 'clear':
        return { type: 'clear' }
      case 'backspace':
        if (this.position === 0) return null
        this.chars.splice(this.position - 1, 1)
        this.position -= 1
        return { type: 'redraw' }
      case 'delete':
        if (this.position >= this.chars.length) return null
        this.chars.splice(this.position, 1)
        return { type: 'redraw' }
      case 'left':
        if (this.position === 0) return null
        this.position -= 1
        return { type: 'redraw' }
      case 'right':
        if (this.position >= this.chars.length) return null
        this.position += 1
        return { type: 'redraw' }
      case 'home':
        if (this.position === 0) return null
        this.position = 0
        return { type: 'redraw' }
      case 'end':
        if (this.position === this.chars.length) return null
        this.position = this.chars.length
        return { type: 'redraw' }
      case 'up':
        return this.historyUp() ? { type: 'redraw' } : null
      case 'down':
        return this.historyDown() ? { type: 'redraw' } : null
    }
  }

  private historyUp(): boolean {
    if (this.entries.length === 0) return false
    if (this.historyIndex === null) {
      this.draft = [...this.chars]
      this.historyIndex = this.entries.length - 1
    } else if (this.historyIndex > 0) {
      this.historyIndex -= 1
    } else {
      return false
    }
    this.load(Array.from(this.entries[this.historyIndex] ?? ''))
    return true
  }

  private historyDown(): boolean {
    if (this.historyIndex === null) return false
    if (this.historyIndex < this.entries.length - 1) {
      this.historyIndex += 1
      this.load(Array.from(this.entries[this.historyIndex] ?? ''))
    } else {
      // Pasado el más reciente se recupera el borrador que se estaba escribiendo.
      this.historyIndex = null
      this.load(this.draft)
      this.draft = []
    }
    return true
  }
}
