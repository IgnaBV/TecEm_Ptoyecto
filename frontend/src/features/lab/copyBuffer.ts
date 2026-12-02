import { toSingleLine } from './sanitize.ts'

/** Longitud máxima del último comando copiado en el tutor. */
export const LAST_COPIED_MAX_LENGTH = 500

/**
 * Último comando copiado desde el tutor. Vive solo en memoria (nunca se persiste)
 * y sirve de respaldo para pegar con clic derecho cuando el navegador no deja
 * leer el portapapeles. Nunca se ejecuta: solo se inserta en la línea.
 */
let lastCopied = ''

export function setLastCopied(text: string): void {
  const sanitized = toSingleLine(text).trim()
  lastCopied = Array.from(sanitized).slice(0, LAST_COPIED_MAX_LENGTH).join('')
}

export function getLastCopied(): string {
  return lastCopied
}

/** Olvida el comando copiado (reinicio del laboratorio, sesión nueva o conversación limpia). */
export function clearLastCopied(): void {
  lastCopied = ''
}
