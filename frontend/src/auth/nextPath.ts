import { ROUTES } from '../config/navigation.ts'
import { hasControlCharacter } from '../features/auth/validation.ts'

/** Destino tras iniciar sesión cuando no hay `next` válido. */
export const DEFAULT_AFTER_LOGIN = ROUTES.home

/**
 * Acepta solo rutas internas: empiezan por "/", no por "//" ni "/\" (que el navegador
 * interpretaría como dominio externo), no tienen caracteres de control y no vuelven a /acceso.
 */
export function safeNextPath(raw: string | null | undefined): string {
  if (typeof raw !== 'string') return DEFAULT_AFTER_LOGIN
  if (!raw.startsWith('/') || raw.startsWith('//') || raw.startsWith('/\\')) return DEFAULT_AFTER_LOGIN
  if (raw.includes('\\') || hasControlCharacter(raw)) return DEFAULT_AFTER_LOGIN
  if (raw === ROUTES.acceso || raw.startsWith(`${ROUTES.acceso}?`)) return DEFAULT_AFTER_LOGIN
  return raw
}

/** URL de acceso que devuelve a `path` tras iniciar sesión. */
export function loginPathFor(path: string): string {
  return `${ROUTES.acceso}?next=${encodeURIComponent(safeNextPath(path))}`
}
