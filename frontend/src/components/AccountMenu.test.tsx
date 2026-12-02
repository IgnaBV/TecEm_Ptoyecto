import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderRoute } from '../test/renderRoute.tsx'
import { authResponse, mockApi, NOT_AUTHENTICATED } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'

function signedIn() {
  return mockApi({
    'GET /auth/me': () => jsonResponse(authResponse()),
    'POST /auth/logout': () => new Response(null, { status: 204 }),
  })
}

describe('AccountMenu', () => {
  it('sin sesión muestra el botón Iniciar sesión que lleva a /acceso', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    renderRoute('/misiones')
    const login = await screen.findByRole('link', { name: 'Iniciar sesión' })
    expect(login).toHaveAttribute('href', '/acceso')
  })

  it('con sesión muestra el nombre visible, y abre Perfil y Cerrar sesión con el teclado', async () => {
    const user = userEvent.setup()
    signedIn()
    renderRoute('/misiones')
    const trigger = await screen.findByRole('button', { name: 'Cuenta de Ana López' })
    expect(trigger).toHaveAttribute('aria-expanded', 'false')

    trigger.focus()
    await user.keyboard('{Enter}')
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Perfil' })).toHaveAttribute('href', '/perfil')
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()

    await user.tab()
    expect(screen.getByRole('link', { name: 'Perfil' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toHaveFocus()
  })

  it('se cierra con Escape y devuelve el foco al botón', async () => {
    const user = userEvent.setup()
    signedIn()
    renderRoute('/misiones')
    const trigger = await screen.findByRole('button', { name: 'Cuenta de Ana López' })
    await user.click(trigger)
    expect(screen.getByRole('link', { name: 'Perfil' })).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('link', { name: 'Perfil' })).toBeNull()
    expect(trigger).toHaveAttribute('aria-expanded', 'false')
    expect(trigger).toHaveFocus()
  })

  it('se cierra al pulsar fuera del menú', async () => {
    const user = userEvent.setup()
    signedIn()
    renderRoute('/misiones')
    await user.click(await screen.findByRole('button', { name: 'Cuenta de Ana López' }))
    expect(screen.getByRole('link', { name: 'Perfil' })).toBeInTheDocument()

    await user.click(screen.getByRole('heading', { level: 1, name: 'Misiones' }))
    expect(screen.queryByRole('link', { name: 'Perfil' })).toBeNull()
  })

  it('Cerrar sesión termina la sesión y vuelve al botón de acceso', async () => {
    const user = userEvent.setup()
    const fetchMock = signedIn()
    renderRoute('/misiones')
    await user.click(await screen.findByRole('button', { name: 'Cuenta de Ana López' }))
    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))

    expect(await screen.findByRole('link', { name: 'Iniciar sesión' })).toBeInTheDocument()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/auth/logout'))).toBe(true),
    )
  })
})
