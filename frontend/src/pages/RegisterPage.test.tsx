import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { renderRoute } from '../test/renderRoute.tsx'
import { apiError, authResponse, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'

async function renderRegister(path = '/registro') {
  const router = renderRoute(path)
  await screen.findByRole('heading', { level: 1, name: 'Crear cuenta' })
  return router
}

function registerCalls(fetchMock: ReturnType<typeof mockApi>) {
  return fetchMock.mock.calls.filter(([url, init]) => String(url).endsWith('/auth/register') && init?.method === 'POST')
}

async function fillValid(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Nombre visible'), '  Ana   López ')
  await user.type(screen.getByLabelText('Nombre de usuario'), 'Ana.Lopez')
  await user.type(screen.getByLabelText('Correo electrónico'), 'Ana@Example.com')
  await user.type(screen.getByLabelText('Contraseña'), 'frase de paso larga')
  await user.type(screen.getByLabelText('Repite la contraseña'), 'frase de paso larga')
}

describe('RegisterPage', () => {
  it('muestra los campos del contrato y la ayuda de la contraseña', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    await renderRegister()
    expect(screen.getByLabelText('Nombre visible')).toBeInTheDocument()
    expect(screen.getByLabelText('Nombre de usuario')).toBeInTheDocument()
    expect(screen.getByLabelText('Correo electrónico')).toBeInTheDocument()
    expect(screen.getByLabelText('Contraseña')).toHaveAccessibleDescription(/Mínimo 12 caracteres\. Puedes usar una frase\./)
    expect(screen.getByLabelText('Repite la contraseña')).toBeInTheDocument()
    expect(screen.getByLabelText('Nombre de usuario')).toHaveAccessibleDescription(/De 3 a 30 caracteres/)
  })

  it('marca en línea los campos no válidos y no envía el formulario', async () => {
    const user = userEvent.setup()
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    const fetchMock = mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    await renderRegister()

    await user.type(screen.getByLabelText('Nombre de usuario'), 'a b')
    await user.type(screen.getByLabelText('Contraseña'), 'corta')
    await user.type(screen.getByLabelText('Repite la contraseña'), 'otra')
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }))

    expect(screen.getByLabelText('Nombre visible')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Nombre de usuario')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Nombre de usuario')).toHaveAccessibleDescription(/Usa de 3 a 30 caracteres/)
    expect(screen.getByLabelText('Contraseña')).toHaveAccessibleDescription(/al menos 12 caracteres/)
    expect(screen.getByLabelText('Repite la contraseña')).toHaveAccessibleDescription(/no coinciden/)
    expect(registerCalls(fetchMock)).toHaveLength(0)
  })

  it('envía el registro normalizado y deja la sesión iniciada', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/register': () => jsonResponse(authResponse(userPublic({ username: 'ana.lopez' })), 201),
    })
    const router = await renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    const [, init] = registerCalls(fetchMock)[0] ?? []
    expect(JSON.parse(String(init?.body))).toEqual({
      display_name: 'Ana López',
      username: 'ana.lopez',
      email: 'ana@example.com',
      password: 'frase de paso larga',
    })
  })

  it('muestra username_taken como error del servidor en role="alert"', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/register': () => apiError('username_taken', 409),
    })
    await renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Ese nombre de usuario ya está en uso.')
  })

  it('muestra email_taken como error del servidor', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /auth/me': NOT_AUTHENTICATED,
      'POST /auth/register': () => apiError('email_taken', 409),
    })
    await renderRegister()
    await fillValid(user)
    await user.click(screen.getByRole('button', { name: 'Crear cuenta' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya existe una cuenta con ese correo electrónico.')
  })

  it('enlaza a iniciar sesión conservando next', async () => {
    mockApi({ 'GET /auth/me': NOT_AUTHENTICATED })
    await renderRegister('/registro?next=%2Fperfil')
    expect(screen.getByRole('link', { name: 'Iniciar sesión' })).toHaveAttribute('href', '/acceso?next=%2Fperfil')
  })
})
