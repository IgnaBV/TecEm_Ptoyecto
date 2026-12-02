import { act, render, renderHook, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { createMemoryRouter, MemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it } from 'vitest'
import { csrfStore } from '../services/apiClient.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { apiError, authResponse, CSRF_TOKEN, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { AuthProvider } from './AuthProvider.tsx'
import { RequireAuth } from './RequireAuth.tsx'

function wrapper({ children }: { children: ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>
}

describe('AuthProvider', () => {
  it('pasa de loading a authenticated con GET /auth/me al arrancar', async () => {
    const fetchMock = mockApi({ 'GET /auth/me': () => jsonResponse(authResponse()) })
    const { result } = renderHook(() => useAuth(), { wrapper })

    expect(result.current.status).toBe('loading')
    await waitFor(() => expect(result.current.status).toBe('authenticated'))
    expect(result.current.user?.username).toBe('ana.lopez')
    expect(result.current.sessionExpired).toBe(false)
    expect(csrfStore.get()).toBe(CSRF_TOKEN)
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe('include')
  })

  it('pasa a guest sin aviso de caducidad cuando /auth/me responde 401', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('guest'))
    expect(result.current.user).toBeNull()
    expect(result.current.sessionExpired).toBe(false)
  })

  it('muestra el estado error con un mensaje y reintenta con retry', async () => {
    let attempts = 0
    mockApi({
      'GET /auth/me': () => {
        attempts += 1
        if (attempts === 1) throw new TypeError('Failed to fetch')
        return jsonResponse(authResponse())
      },
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('error'))
    expect(result.current.error).toMatch(/No se pudo conectar/)

    act(() => result.current.retry())
    expect(result.current.status).toBe('loading')
    await waitFor(() => expect(result.current.status).toBe('authenticated'))
  })

  it('login y register dejan al usuario autenticado', async () => {
    mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/login': () => jsonResponse(authResponse()),
      'POST /auth/register': () => jsonResponse(authResponse(userPublic({ username: 'nueva.cuenta' })), 201),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('guest'))

    await act(async () => {
      await result.current.login({ email: 'ana@example.com', password: 'contraseña-larga' })
    })
    expect(result.current.status).toBe('authenticated')

    await act(async () => {
      await result.current.register({
        display_name: 'Nueva',
        username: 'nueva.cuenta',
        email: 'nueva@example.com',
        password: 'contraseña-larga',
      })
    })
    expect(result.current.user?.username).toBe('nueva.cuenta')
  })

  it('un login fallido no cambia el estado', async () => {
    mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/login': () => apiError('invalid_credentials', 401),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('guest'))
    await act(async () => {
      await result.current.login({ email: 'ana@example.com', password: 'mal' }).catch(() => undefined)
    })
    expect(result.current.status).toBe('guest')
  })

  it('logout limpia el usuario y el token CSRF aunque el servidor falle', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'POST /auth/logout': () => apiError('csrf_failed', 403),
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

  it('un 401 en una llamada autenticada pasa a guest con aviso de caducidad', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'PATCH /users/me': NOT_AUTHENTICATED,
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))

    await act(async () => {
      await result.current.updateDisplayName('Otra').catch(() => undefined)
    })
    expect(result.current.status).toBe('guest')
    expect(result.current.sessionExpired).toBe(true)
    expect(csrfStore.get()).toBeNull()

    act(() => result.current.dismissSessionExpired())
    expect(result.current.sessionExpired).toBe(false)
  })

  it('updateDisplayName y refreshProfile actualizan el usuario', async () => {
    mockApi({
      'GET /auth/me': () => jsonResponse(authResponse()),
      'GET /users/me': () => jsonResponse(userPublic({ display_name: 'Desde servidor' })),
      'PATCH /users/me': () => jsonResponse(userPublic({ display_name: 'Ana B' })),
    })
    const { result } = renderHook(() => useAuth(), { wrapper })
    await waitFor(() => expect(result.current.status).toBe('authenticated'))

    await act(async () => {
      await result.current.refreshProfile()
    })
    expect(result.current.user?.display_name).toBe('Desde servidor')

    await act(async () => {
      await result.current.updateDisplayName('Ana B')
    })
    expect(result.current.user?.display_name).toBe('Ana B')
  })

  it('useAuth falla fuera del proveedor', () => {
    expect(() => renderHook(() => useAuth())).toThrow(/AuthProvider/)
  })
})

describe('RequireAuth', () => {
  it('muestra un indicador mientras comprueba la sesión', async () => {
    mockApi({ 'GET /auth/me': () => new Promise<Response>(() => undefined) })
    render(
      <MemoryRouter>
        <AuthProvider>
          <RequireAuth>
            <p>Contenido privado</p>
          </RequireAuth>
        </AuthProvider>
      </MemoryRouter>,
    )
    expect(screen.getByRole('status')).toHaveTextContent('Comprobando tu sesión')
    expect(screen.queryByText('Contenido privado')).toBeNull()
  })

  it('redirige a /acceso con next cuando no hay sesión', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    const router = createMemoryRouter(
      [
        { path: '/acceso', element: <p>Pantalla de acceso</p> },
        {
          element: (
            <AuthProvider>
              <RequireAuth>
                <p>Contenido privado</p>
              </RequireAuth>
            </AuthProvider>
          ),
          children: [{ path: '/perfil', element: null }],
        },
      ],
      { initialEntries: ['/perfil?tab=datos'] },
    )
    render(<RouterProvider router={router} />)
    expect(await screen.findByText('Pantalla de acceso')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?next=%2Fperfil%3Ftab%3Ddatos')
    expect(screen.queryByText('Contenido privado')).toBeNull()
  })

  it('muestra el contenido con sesión y reintenta tras un error de conexión', async () => {
    const user = userEvent.setup()
    let attempts = 0
    mockApi({
      'GET /auth/me': () => {
        attempts += 1
        if (attempts === 1) throw new TypeError('Failed to fetch')
        return jsonResponse(authResponse())
      },
    })
    render(
      <MemoryRouter>
        <AuthProvider>
          <RequireAuth>
            <p>Contenido privado</p>
          </RequireAuth>
        </AuthProvider>
      </MemoryRouter>,
    )
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('Contenido privado')).toBeInTheDocument()
  })
})
