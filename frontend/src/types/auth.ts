/** Forma pública de un usuario (contrato §7). Nunca incluye el hash de la contraseña. */
export type AuthRole = 'STUDENT' | 'TEACHER' | 'ADMIN'
export type AuthAccountStatus = 'ACTIVE' | 'DISABLED'

export interface UserPublic {
  id: number
  username: string
  email: string
  display_name: string
  role: AuthRole
  status: AuthAccountStatus
  created_at: string
  last_login_at: string | null
}

/** Respuesta de register, login y GET /auth/me. */
export interface AuthResponse {
  user: UserPublic
  csrf_token: string
}

export interface RegisterRequest {
  display_name: string
  username: string
  email: string
  password: string
}

export interface LoginRequest {
  email: string
  password: string
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function isUserPublic(value: unknown): value is UserPublic {
  return (
    isRecord(value) &&
    typeof value['id'] === 'number' &&
    typeof value['username'] === 'string' &&
    typeof value['email'] === 'string' &&
    typeof value['display_name'] === 'string' &&
    typeof value['role'] === 'string' &&
    typeof value['created_at'] === 'string' &&
    (value['last_login_at'] === null || typeof value['last_login_at'] === 'string')
  )
}

export function isAuthResponse(value: unknown): value is AuthResponse {
  return isRecord(value) && isUserPublic(value['user']) && typeof value['csrf_token'] === 'string'
}
