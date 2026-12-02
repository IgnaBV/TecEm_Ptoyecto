/** Validaciones de formularios de cuenta (contrato §2.1 y §4). Espejo de las reglas del backend. */

export const USERNAME_PATTERN = /^[a-z0-9](?:[a-z0-9._-]{1,28})[a-z0-9]$/
export const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
export const DISPLAY_NAME_MAX_LENGTH = 60
export const PASSWORD_MIN_LENGTH = 12
export const PASSWORD_MAX_LENGTH = 128

/** Caracteres de control (C0 y DEL), que no se aceptan en nombres ni en rutas. */
export function hasControlCharacter(value: string): boolean {
  return Array.from(value).some((char) => {
    const code = char.codePointAt(0) ?? 0
    return code < 0x20 || code === 0x7f
  })
}

/** Nombre visible: sin espacios a los lados, espacios internos colapsados, sin control. */
export function normalizeDisplayName(value: string): string {
  return value.replace(/\s+/g, ' ').trim()
}

export function validateDisplayName(value: string): string | null {
  const name = normalizeDisplayName(value)
  if (name === '') return 'Escribe tu nombre visible.'
  if (Array.from(name).length > DISPLAY_NAME_MAX_LENGTH) {
    return `El nombre visible no puede superar ${DISPLAY_NAME_MAX_LENGTH} caracteres.`
  }
  if (hasControlCharacter(name)) return 'El nombre visible no puede contener caracteres de control.'
  return null
}

export function normalizeUsername(value: string): string {
  return value.trim().toLowerCase()
}

export function validateUsername(value: string): string | null {
  return USERNAME_PATTERN.test(normalizeUsername(value))
    ? null
    : 'Usa de 3 a 30 caracteres: letras minúsculas, números, puntos, guiones y guiones bajos.'
}

export function normalizeEmail(value: string): string {
  return value.trim().toLowerCase()
}

export function validateEmail(value: string): string | null {
  const email = normalizeEmail(value)
  if (email === '') return 'Escribe tu correo electrónico.'
  if (email.length > 254 || !EMAIL_PATTERN.test(email)) return 'Revisa el formato del correo electrónico.'
  return null
}

/** Longitud en puntos de código (las frases con espacios y Unicode cuentan igual que en el backend). */
export function validateNewPassword(value: string, username: string, email: string): string | null {
  const length = Array.from(value).length
  if (length < PASSWORD_MIN_LENGTH) return `La contraseña debe tener al menos ${PASSWORD_MIN_LENGTH} caracteres.`
  if (length > PASSWORD_MAX_LENGTH) return `La contraseña no puede superar ${PASSWORD_MAX_LENGTH} caracteres.`
  const lowered = value.toLowerCase()
  if (lowered === normalizeUsername(username) || lowered === normalizeEmail(email)) {
    return 'La contraseña no puede ser igual a tu usuario ni a tu correo.'
  }
  return null
}
