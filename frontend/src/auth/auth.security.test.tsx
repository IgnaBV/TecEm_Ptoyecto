import { act, renderHook, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiClient, csrfStore } from '../services/apiClient.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { renderRoute } from '../test/renderRoute.tsx'
import { authResponse, CSRF_TOKEN, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { AuthProvider } from './AuthProvider.tsx'
import { safeNextPath, DEFAULT_AFTER_LOGIN } from './nextPath.ts'

function wrapper({ children }: { children: ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>
}

function storageValues(): string {
  const values: string[] = []
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index)
      if (key !== null) values.push(key, storage.getItem(key) ?? '')
    }
  }
  return values.join('\n')
}

afterEach(() => {
  vi.restoreAllMocks()
  csrfStore.clear()
})

describe('redirección tras iniciar sesión (next)', () => {
  // Valores tal como llegan en la URL (ya codificados). LoginPage los lee con URLSearchParams.
  const UNSAFE_NEXT_RAW = [
    ['URL externa', 'https://evil.com'],
    ['doble barra', '//evil.com'],
    ['barra invertida tras barra', '%2F%5Cevil.com'],
    ['doble barra invertida', '%5C%5Cevil.com'],
    ['javascript:', 'javascript:alert(1)'],
    ['doble barra codificada', '%2F%2Fevil.com'],
    ['URL externa codificada', 'https%3A%2F%2Fevil.com'],
    ['javascript: codificado', 'javascript%3Aalert(1)'],
    ['tabulador antes de la doble barra', '%09%2F%2Fevil.com'],
    ['salto de línea antes de la doble barra', '%0A%2F%2Fevil.com'],
    ['vuelve a acceso codificado', '%2Facceso%3Fnext%3D%252Fperfil'],
  ] as const

  it.each(UNSAFE_NEXT_RAW)('safeNextPath rechaza %s', (_label, raw) => {
    const next = new URLSearchParams(`next=${raw}`).get('next')
    expect(safeNextPath(next)).toBe(DEFAULT_AFTER_LOGIN)
  })

  it('safeNextPath acepta rutas internas simples', () => {
    expect(safeNextPath('/ranking')).toBe('/ranking')
    expect(safeNextPath('/perfil?tab=datos')).toBe('/perfil?tab=datos')
  })

  it.each(UNSAFE_NEXT_RAW)('la pantalla de acceso no navega fuera de la app con next: %s', async (_label, raw) => {
    mockApi({ 'GET /auth/me': () => jsonResponse(authResponse()) })
    const router = renderRoute(`/acceso?next=${raw}`)
    await waitFor(() => expect(router.state.location.pathname).toBe(DEFAULT_AFTER_LOGIN))
    expect(router.state.location.search).toBe('')
    expect(router.state.location.hash).toBe('')
  })

  it('con una ruta interna válida sí navega a ella', async () => {
    mockApi({ 'GET /auth/me': () => jsonResponse(authResponse()) })
    const router = renderRoute(`/acceso?next=${encodeURIComponent('/ranking')}`)
    await waitFor(() => expect(router.state.location.pathname).toBe('/ranking'))
  })

  it.each(['/perfil', '/progreso', '/ranking'])('%s exige sesión y envía a /acceso con next', async (path) => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    const router = renderRoute(path)
    await waitFor(() => expect(router.state.location.pathname).toBe('/acceso'))
    expect(router.state.location.search).toBe(`?next=${encodeURIComponent(path)}`)
    expect(await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })).toBeInTheDocument()
  })
})

describe('almacenamiento del navegador durante la cuenta', () => {
  it('login y logout no escriben nada en localStorage ni en sessionStorage', async () => {
    mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/login': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('guest'))

    const setItem = vi.spyOn(Storage.prototype, 'setItem')
    const removeItem = vi.spyOn(Storage.prototype, 'removeItem')
    const clear = vi.spyOn(Storage.prototype, 'clear')

    await act(async () => {
      await result.current.login({ email: 'ana@example.com', password: 'contraseña-larga-2026' })
    })
    expect(result.current.status).toBe('authenticated')
    await act(async () => {
      await result.current.logout()
    })
    expect(result.current.status).toBe('guest')

    expect(setItem).not.toHaveBeenCalled()
    expect(removeItem).not.toHaveBeenCalled()
    expect(clear).not.toHaveBeenCalled()
  })

  it('el token CSRF y los datos del usuario nunca aparecen en el almacenamiento', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'PATCH /users/me': () => jsonResponse(userPublic({ display_name: 'Otra' })),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))
    expect(csrfStore.get()).toBe(CSRF_TOKEN)
    await act(async () => {
      await result.current.updateDisplayName('Otra')
    })
    expect(storageValues()).not.toContain(CSRF_TOKEN)
    expect(storageValues()).not.toContain('ana@example.com')
    expect(storageValues()).not.toContain('rq_session')
  })
})

describe('logout limpia el estado privado', () => {
  it('borra usuario y token CSRF, y las peticiones posteriores no llevan CSRF', async () => {
    const fetchMock = mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
      'POST /probe': () => jsonResponse({ ok: true }),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))

    await act(async () => {
      await result.current.logout()
    })
    expect(result.current.status).toBe('guest')
    expect(result.current.user).toBeNull()
    expect(csrfStore.get()).toBeNull()

    const logoutCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/auth/logout'))
    expect(logoutCall?.[1]?.credentials).toBe('include')
    expect(logoutCall?.[1]?.headers).toMatchObject({ 'X-CSRF-Token': CSRF_TOKEN })

    await apiClient.post('/probe', { after: true })
    const probeCall = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/probe'))
    const probeHeaders = (probeCall?.[1]?.headers ?? {}) as Record<string, string>
    expect(probeHeaders['X-CSRF-Token']).toBeUndefined()
  })

  it('cierra la sesión localmente aunque el servidor no responda', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => {
        throw new TypeError('Failed to fetch')
      },
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))
    await act(async () => {
      await result.current.logout()
    })
    expect(result.current.status).toBe('guest')
    expect(result.current.user).toBeNull()
    expect(csrfStore.get()).toBeNull()
  })
})

describe('cierre voluntario frente a caducidad', () => {
  it('un logout voluntario no muestra el aviso de sesión caducada', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => new Response(null, { status: 204 }),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))
    await act(async () => {
      await result.current.logout()
    })
    expect(result.current.sessionExpired).toBe(false)
  })
})
