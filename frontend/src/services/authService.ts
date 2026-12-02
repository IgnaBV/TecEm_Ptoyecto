import {
  isAuthResponse,
  isUserPublic,
  type AuthResponse,
  type LoginRequest,
  type RegisterRequest,
  type UserPublic,
} from '../types/auth.ts'
import { ApiError, apiClient, csrfStore } from './apiClient.ts'

/** Mensajes en español para los códigos de error de cuenta (contrato §7). */
export const AUTH_ERROR_MESSAGES: Readonly<Record<string, string>> = {
  username_taken: 'Ese nombre de usuario ya está en uso.',
  email_taken: 'Ya existe una cuenta con ese correo electrónico.',
  invalid_credentials: 'Correo o contraseña incorrectos.',
  account_disabled: 'Esta cuenta está desactivada. No puedes iniciar sesión con ella.',
  auth_rate_limited: 'Has hecho demasiados intentos. Espera unos minutos y vuelve a intentarlo.',
  csrf_failed: 'La sesión de seguridad ha cambiado. Recarga la página e inténtalo de nuevo.',
  not_authenticated: 'Tu sesión ha caducado. Vuelve a iniciar sesión.',
}

function ensure<T>(data: unknown, guard: (value: unknown) => value is T, path: string): T {
  if (!guard(data)) {
    throw new ApiError(`La respuesta de ${path} no cumple el contrato de cuentas`, {
      kind: 'parse',
      url: path,
      body: data,
    })
  }
  return data
}

/** Código del error de cuenta (`detail.code`), si lo hay. */
export function authErrorCode(error: unknown): string | null {
  if (!(error instanceof ApiError) || typeof error.body !== 'object' || error.body === null) return null
  const detail = (error.body as Record<string, unknown>)['detail']
  if (typeof detail !== 'object' || detail === null) return null
  const code = (detail as Record<string, unknown>)['code']
  return typeof code === 'string' ? code : null
}

/** Texto en español para cualquier fallo de las operaciones de cuenta. */
export function describeAuthError(error: unknown): string {
  const code = authErrorCode(error)
  if (code !== null && AUTH_ERROR_MESSAGES[code]) return AUTH_ERROR_MESSAGES[code]
  if (error instanceof ApiError) {
    switch (error.kind) {
      case 'network':
        return 'No se pudo conectar con el servidor. Inténtalo de nuevo en un momento.'
      case 'timeout':
        return 'El servidor tardó demasiado en responder. Inténtalo de nuevo.'
      case 'http':
        return error.status === 422
          ? 'Revisa los datos del formulario: alguno no es válido.'
          : 'No se pudo completar la operación. Inténtalo de nuevo.'
      default:
        return 'No se pudo completar la operación. Inténtalo de nuevo.'
    }
  }
  return 'Ha ocurrido un error inesperado.'
}

/** 401: la sesión de cuenta ya no es válida. */
export function isUnauthorizedError(error: unknown): boolean {
  return error instanceof ApiError && error.kind === 'http' && error.status === 401
}

/** POST /auth/register → 201 con la sesión ya iniciada. */
export async function register(input: RegisterRequest): Promise<AuthResponse> {
  const path = '/auth/register'
  const data = await apiClient.post(path, input)
  const response = ensure(data, isAuthResponse, path)
  csrfStore.set(response.csrf_token)
  return response
}

/** POST /auth/login → 200 con la sesión iniciada. */
export async function login(input: LoginRequest): Promise<AuthResponse> {
  const path = '/auth/login'
  const data = await apiClient.post(path, input)
  const response = ensure(data, isAuthResponse, path)
  csrfStore.set(response.csrf_token)
  return response
}

/** POST /auth/logout → 204. Borra el token CSRF aunque la petición falle. */
export async function logout(): Promise<void> {
  try {
    await apiClient.post('/auth/logout')
  } finally {
    csrfStore.clear()
  }
}

/** GET /auth/me: la cookie de sesión identifica al usuario. */
export async function me(signal?: AbortSignal): Promise<AuthResponse> {
  const path = '/auth/me'
  const data = await apiClient.get(path, signal ? { signal } : {})
  const response = ensure(data, isAuthResponse, path)
  csrfStore.set(response.csrf_token)
  return response
}

/** GET /users/me */
export async function getProfile(signal?: AbortSignal): Promise<UserPublic> {
  const path = '/users/me'
  const data = await apiClient.get(path, signal ? { signal } : {})
  return ensure(data, isUserPublic, path)
}

/** PATCH /users/me: solo el nombre visible es editable. */
export async function updateProfile(displayName: string): Promise<UserPublic> {
  const path = '/users/me'
  const data = await apiClient.patch(path, { display_name: displayName })
  return ensure(data, isUserPublic, path)
}
