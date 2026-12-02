import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { csrfStore } from '../services/apiClient.ts'
import { renderRoute } from '../test/renderRoute.tsx'
import { apiError, authResponse, CSRF_TOKEN, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'

function signedIn(extra: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    'GET /auth/me': () => jsonResponse(authResponse()),
    'GET /users/me': () => jsonResponse(userPublic()),
    ...extra,
  })
}

async function renderProfile() {
  const router = renderRoute('/perfil')
  await screen.findByRole('heading', { level: 1, name: 'Mi perfil' })
  return router
}

describe('ProfilePage', () => {
  it('muestra nombre visible, usuario, correo, rol, fecha de alta y último acceso', async () => {
    signedIn()
    await renderProfile()
    expect(await screen.findByTestId('profile-display-name')).toHaveTextContent('Ana López')
    expect(screen.getByText('ana.lopez')).toBeInTheDocument()
    expect(screen.getByText('ana@example.com')).toBeInTheDocument()
    expect(screen.getByText('Estudiante')).toBeInTheDocument()
    expect(screen.getByText('Fecha de alta')).toBeInTheDocument()
    expect(screen.getByText('Último acceso')).toBeInTheDocument()
    expect(screen.queryByText(/contraseña|password/i)).toBeNull()
  })

  it('edita el nombre visible y lo guarda con PATCH', async () => {
    const user = userEvent.setup()
    const fetchMock = signedIn({
      'PATCH /users/me': () => jsonResponse(userPublic({ display_name: 'Ana B' })),
    })
    await renderProfile()

    await user.click(screen.getByRole('button', { name: 'Editar nombre' }))
    const input = screen.getByLabelText('Nombre visible')
    await user.clear(input)
    await user.type(input, 'Ana B')
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByTestId('profile-display-name')).toHaveTextContent('Ana B')
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ display_name: 'Ana B' })
    expect(patch?.[1]?.headers).toMatchObject({ 'X-CSRF-Token': CSRF_TOKEN })
  })

  it('cancelar no envía nada y restaura la vista', async () => {
    const user = userEvent.setup()
    const fetchMock = signedIn()
    await renderProfile()
    await user.click(screen.getByRole('button', { name: 'Editar nombre' }))
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByLabelText('Nombre visible')).toBeNull()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
  })

  it('valida el nombre visible en línea', async () => {
    const user = userEvent.setup()
    const fetchMock = signedIn()
    await renderProfile()
    await user.click(screen.getByRole('button', { name: 'Editar nombre' }))
    await user.clear(screen.getByLabelText('Nombre visible'))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))
    const input = screen.getByLabelText('Nombre visible')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription('Escribe tu nombre visible.')
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
  })

  it('un 401 al guardar pasa a invitado con el aviso de caducidad', async () => {
    const user = userEvent.setup()
    signedIn({ 'PATCH /users/me': () => apiError('not_authenticated', 401) })
    const router = await renderProfile()

    await user.click(screen.getByRole('button', { name: 'Editar nombre' }))
    await user.click(screen.getByRole('button', { name: 'Guardar' }))

    expect(await screen.findByText('Tu sesión ha caducado. Vuelve a iniciar sesión.')).toBeInTheDocument()
    await waitFor(() => expect(router.state.location.pathname).toBe('/acceso'))
    expect(csrfStore.get()).toBeNull()
  })

  it('cerrar sesión limpia la cuenta y vuelve a Inicio', async () => {
    const user = userEvent.setup()
    const fetchMock = signedIn({ 'POST /auth/logout': () => new Response(null, { status: 204 }) })
    const router = await renderProfile()

    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/auth/logout'))).toBe(true)
    expect(csrfStore.get()).toBeNull()
  })

  it('un invitado que abre /perfil va a /acceso con next', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    const router = renderRoute('/perfil')
    await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })
    expect(router.state.location.search).toBe('?next=%2Fperfil')
    expect(within(document.body).queryByRole('heading', { name: 'Mi perfil' })).toBeNull()
  })
})
