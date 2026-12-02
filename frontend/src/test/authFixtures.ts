import { vi } from 'vitest'
import type { AuthResponse, UserPublic } from '../types/auth.ts'
import { jsonResponse } from './fixtures.ts'

export const API_PREFIX = 'http://localhost:8000/api/v1'
export const CSRF_TOKEN = 'csrf-fixture-token'

export function userPublic(overrides: Partial<UserPublic> = {}): UserPublic {
  return {
    id: 7,
    username: 'ana.lopez',
    email: 'ana@example.com',
    display_name: 'Ana López',
    role: 'STUDENT',
    status: 'ACTIVE',
    created_at: '2026-11-01T10:00:00Z',
    last_login_at: '2026-12-01T09:00:00Z',
    ...overrides,
  }
}

export function authResponse(user: UserPublic = userPublic()): AuthResponse {
  return { user, csrf_token: CSRF_TOKEN }
}

export function apiError(code: string, status: number, message = 'Mensaje de prueba'): Response {
  return jsonResponse({ detail: { code, message } }, status)
}

export const NOT_AUTHENTICATED = () => apiError('not_authenticated', 401, 'Debes iniciar sesión.')

export interface FakeRequest {
  method: string
  path: string
  body: unknown
  headers: Record<string, string>
}

export type FakeHandler = (request: FakeRequest) => Response | Promise<Response>

/**
 * Backend falso de la API de cuenta. Las claves son "MÉTODO /ruta" (sin /api/v1).
 * Lo no declarado responde 404 `not_found`.
 */
export function mockApi(handlers: Record<string, FakeHandler>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const path = url.pathname.replace('/api/v1', '')
    const method = init?.method ?? 'GET'
    const headers = (init?.headers ?? {}) as Record<string, string>
    const body: unknown = typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    const handler = handlers[`${method} ${path}`]
    if (!handler) return apiError('not_found', 404, 'No encontrado')
    return handler({ method, path, body, headers })
  })
  vi.stubGlobal('fetch', fn)
  return fn
}
