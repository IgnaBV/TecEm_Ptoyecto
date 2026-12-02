import { sanitize, toTerminalText } from './sanitize.ts'

/**
 * Colores de la terminal a partir de los tokens de index.css
 * (docs/design/visual-guide.md). xterm no lee variables CSS, así que se repiten aquí.
 */
export const LAB_COLORS = {
  background: '#121313', // surface-sunken
  foreground: '#eeeae6', // fg
  muted: '#9a9b98', // fg-muted
  accent: '#cc947b', // accent
  prompt: '#8fc46a', // prompt / success
  warning: '#e0b45e',
  danger: '#e07a6e',
  line: '#3a3c3b',
} as const

export const PROMPT_USER = 'estudiante@rootquest'

function hexToRgb(hex: string): [number, number, number] {
  const value = Number.parseInt(hex.slice(1), 16)
  return [(value >> 16) & 0xff, (value >> 8) & 0xff, value & 0xff]
}

/** Color de primer plano en truecolor (24 bits). */
function fg(hex: string): string {
  const [r, g, b] = hexToRgb(hex)
  return `\x1b[38;2;${r};${g};${b}m`
}

export const RESET = '\x1b[0m'

export function colorize(text: string, hex: string): string {
  return `${fg(hex)}${text}${RESET}`
}

/** Texto visible del prompt: `estudiante@rootquest:<prompt_path>$ `. */
export function promptText(promptPath: string): string {
  return `${PROMPT_USER}:${sanitize(promptPath).replace(/[\n\t]/g, ' ')}$ `
}

/** Prompt con color: usuario en verde, ruta en acento, `$` en el color normal. */
export function formatPrompt(promptPath: string): string {
  const path = sanitize(promptPath).replace(/[\n\t]/g, ' ')
  return `${colorize(PROMPT_USER, LAB_COLORS.prompt)}:${colorize(path, LAB_COLORS.accent)}$ `
}

/** stdout tal cual (saneado) con salto final; vacío si no hay salida. */
export function formatStdout(stdout: string): string {
  return stdout.length > 0 ? `${toTerminalText(stdout)}\r\n` : ''
}

/** stderr en rojo suave, saneado, con salto final. */
export function formatStderr(stderr: string): string {
  return stderr.length > 0 ? `${colorize(toTerminalText(stderr), LAB_COLORS.danger)}\r\n` : ''
}

/** Línea de aviso del propio frontend (errores de red, etc.). */
export function formatNotice(message: string, hex: string = LAB_COLORS.danger): string {
  return `${colorize(toTerminalText(message), hex)}\r\n`
}

export interface RenderedLine {
  /** Secuencia a escribir en xterm. */
  sequence: string
  /** Desplazamiento del cursor desde el inicio del prompt tras pintar (en columnas). */
  cursorOffset: number
}

/**
 * Repinta el prompt y la línea en edición teniendo en cuenta el ajuste de
 * línea: sube hasta la fila donde empieza el prompt, borra hasta el final de
 * la pantalla, vuelve a escribir y coloca el cursor.
 */
export function renderEditLine(
  promptPath: string,
  buffer: string,
  cursor: number,
  previousCursorOffset: number,
  cols: number,
): RenderedLine {
  const width = Math.max(1, cols)
  const promptLength = Array.from(promptText(promptPath)).length
  const line = sanitize(buffer)
  const lineLength = Array.from(line).length
  const end = promptLength + lineLength
  const target = promptLength + Math.min(cursor, lineLength)

  let sequence = ''
  const rowsUp = Math.floor(Math.max(0, previousCursorOffset) / width)
  if (rowsUp > 0) sequence += `\x1b[${rowsUp}A`
  sequence += '\r\x1b[J'
  sequence += formatPrompt(promptPath) + line
  // Al llenar justo la fila, xterm deja el cursor "pendiente de salto": se fuerza.
  if (end > 0 && end % width === 0) sequence += ' \r'

  const endRow = Math.floor(end / width)
  const targetRow = Math.floor(target / width)
  const targetCol = target % width
  if (endRow > targetRow) sequence += `\x1b[${endRow - targetRow}A`
  sequence += '\r'
  if (targetCol > 0) sequence += `\x1b[${targetCol}C`

  return { sequence, cursorOffset: target }
}
