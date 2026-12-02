import { useContext } from 'react'
import { AuthContext, type AuthApi } from '../auth/authContext.ts'

/** Estado de la cuenta. Debe usarse dentro de AuthProvider. */
export function useAuth(): AuthApi {
  const auth = useContext(AuthContext)
  if (auth === null) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return auth
}

/** Como useAuth, pero devuelve null fuera de AuthProvider (el laboratorio trata ese caso como invitado). */
export function useOptionalAuth(): AuthApi | null {
  return useContext(AuthContext)
}
