/**
 * Limpieza de todo lo que se escribe en xterm (contrato §9).
 * El texto del backend (nombres, contenidos de archivos, mensajes) nunca debe
 * poder mover el cursor, cambiar colores, abrir hipervínculos OSC ni similares.
 */

// Secuencias ESC/ANSI: CSI (ESC [ … final), OSC (ESC ] … BEL | ESC \), cadenas
// DCS/SOS/PM/APC (ESC P|X|^|_ … ESC \), y ESC + un carácter (incluye ESC O x).
// También las variantes C1 de 8 bits (CSI = 0x9B, OSC = 0x9D, DCS = 0x90…).
const ESCAPE_SEQUENCES =
  // oxlint-disable-next-line no-control-regex
  /\u001b\[[0-?]*[ -/]*[@-~]|\u009b[0-?]*[ -/]*[@-~]|(?:\u001b\]|\u009d)[\s\S]*?(?:\u0007|\u001b\\|\u009c|$)|(?:\u001b[PX^_]|[\u0090\u0098\u009e\u009f])[\s\S]*?(?:\u001b\\|\u009c|$)|\u001bO[\s\S]?|\u001b[\s\S]?/g

// Controles C0 (salvo \t y \n), DEL y C1.
// oxlint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f]/g

/** Elimina secuencias ESC/ANSI y caracteres de control, conservando `\n` y `\t`. */
export function sanitize(text: string): string {
  return text.replace(ESCAPE_SEQUENCES, '').replace(CONTROL_CHARS, '')
}

/** `sanitize` + saltos de línea en formato de terminal (`\r\n`). */
export function toTerminalText(text: string): string {
  return sanitize(text.replace(/\r\n/g, '\n')).replace(/\n/g, '\r\n')
}

/** Versión de una sola línea: también convierte `\n` y `\t` en espacios. */
export function toSingleLine(text: string): string {
  return sanitize(text.replace(/\r\n?|\n|\t/g, ' '))
}
