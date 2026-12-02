import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { csrfStore } from '../services/apiClient.ts'
import * as authService from '../services/authService.ts'
import type { LoginRequest, RegisterRequest, UserPublic } from '../types/auth.ts'
import { AuthContext, type AuthApi, type AuthStatus } from './authContext.ts'

interface AuthSnapshot {
  status: AuthStatus
  user: UserPublic | null
  sessionExpired: boolean
  error: string | null
}

const LOADING: AuthSnapshot = { status: 'loading', user: null, sessionExpired: false, error: null }
const GUEST: AuthSnapshot = { status: 'guest', user: null, sessionExpired: false, error: null }

/**
 * Estado de la cuenta para toda la app. Comprueba /auth/me al arrancar.
 * Un 401 en una llamada autenticada pasa a invitado con el aviso de caducidad.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthSnapshot>(LOADING)
  const [attempt, setAttempt] = useState(0)

  const expireSession = useCallback(() => {
    csrfStore.clear()
    setState({ status: 'guest', user: null, sessionExpired: true, error: null })
  }, [])

  // Arranque (y reintentos): GET /auth/me.
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    authService.me(signal).then(
      ({ user }) => {
        if (signal.aborted) return
        setState({ status: 'authenticated', user, sessionExpired: false, error: null })
      },
      (err: unknown) => {
        if (signal.aborted) return
        if (authService.isUnauthorizedError(err)) {
          setState(GUEST)
          return
        }
        setState({ status: 'error', user: null, sessionExpired: false, error: authService.describeAuthError(err) })
      },
    )
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => {
    setState(LOADING)
    setAttempt((n) => n + 1)
  }, [])

  const login = useCallback(async (input: LoginRequest) => {
    const { user } = await authService.login(input)
    setState({ status: 'authenticated', user, sessionExpired: false, error: null })
    return user
  }, [])

  const register = useCallback(async (input: RegisterRequest) => {
    const { user } = await authService.register(input)
    setState({ status: 'authenticated', user, sessionExpired: false, error: null })
    return user
  }, [])

  const logout = useCallback(async () => {
    try {
      await authService.logout()
    } catch {
      // Sin respuesta del servidor la sesión local se cierra igualmente.
    } finally {
      csrfStore.clear()
      setState(GUEST)
    }
  }, [])

  /** Llamada autenticada: si el servidor responde 401, la sesión ha caducado. */
  const guardAuthenticated = useCallback(
    async <T,>(task: () => Promise<T>): Promise<T> => {
      try {
        return await task()
      } catch (err) {
        if (authService.isUnauthorizedError(err)) expireSession()
        throw err
      }
    },
    [expireSession],
  )

  const updateDisplayName = useCallback(
    (displayName: string) =>
      guardAuthenticated(async () => {
        const user = await authService.updateProfile(displayName)
        setState((prev) => (prev.status === 'authenticated' ? { ...prev, user } : prev))
        return user
      }),
    [guardAuthenticated],
  )

  const refreshProfile = useCallback(
    () =>
      guardAuthenticated(async () => {
        const user = await authService.getProfile()
        setState((prev) => (prev.status === 'authenticated' ? { ...prev, user } : prev))
        return user
      }),
    [guardAuthenticated],
  )

  const dismissSessionExpired = useCallback(() => {
    setState((prev) => ({ ...prev, sessionExpired: false }))
  }, [])

  const value = useMemo<AuthApi>(
    () => ({
      ...state,
      login,
      register,
      logout,
      retry,
      updateDisplayName,
      refreshProfile,
      expireSession,
      dismissSessionExpired,
    }),
    [state, login, register, logout, retry, updateDisplayName, refreshProfile, expireSession, dismissSessionExpired],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
