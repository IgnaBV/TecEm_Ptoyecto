import { createContext } from 'react'
import type { LoginRequest, RegisterRequest, UserPublic } from '../types/auth.ts'

/** loading: comprobando /auth/me · authenticated · guest (sin sesión) · error (sin conexión, con reintento). */
export type AuthStatus = 'loading' | 'authenticated' | 'guest' | 'error'

export interface AuthApi {
  status: AuthStatus
  user: UserPublic | null
  /** Aviso "Tu sesión ha caducado" tras un 401 en una llamada autenticada. */
  sessionExpired: boolean
  /** Motivo del estado `error`, en español. */
  error: string | null
  login: (input: LoginRequest) => Promise<UserPublic>
  register: (input: RegisterRequest) => Promise<UserPublic>
  /** Cierra la sesión en el servidor y en el cliente. El laboratorio personal no se borra. */
  logout: () => Promise<void>
  /** Vuelve a comprobar la sesión tras un error de conexión. */
  retry: () => void
  updateDisplayName: (displayName: string) => Promise<UserPublic>
  refreshProfile: () => Promise<UserPublic>
  /** Pasa a invitado con aviso de caducidad (401 en una llamada autenticada). */
  expireSession: () => void
  dismissSessionExpired: () => void
}

export const AuthContext = createContext<AuthApi | null>(null)
