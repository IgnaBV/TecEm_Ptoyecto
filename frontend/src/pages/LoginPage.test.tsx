import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { renderRoute } from '../test/renderRoute.tsx'
import { apiError, authResponse, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'

const LOGIN_OK = {
  'GET /auth/me': NOT_AUTHENTICATED,
  'POST /auth/login': () => jsonResponse(authResponse()),
  'GET /users/me': () => jsonResponse(userPublic()),
}

async function renderLogin(path = '/acceso') {
  const router = renderRoute(path)
  await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })
  return router
}

function loginCalls(fetchMock: ReturnType<typeof mockApi>) {
  return fetchMock.mock.calls.filter(([url, init]) => String(url).endsWith('/auth/login') && init?.method === 'POST')
}

describe('LoginPage', () => {
  beforeEach(() => {
    mockApi(LOGIN_OK)
  })

  it('muestra la tarjeta de marca, el formulario y los enlaces de acceso', async () => {
    await renderLogin()
    expect(screen.getByText('Domina tu sistema.')).toBeInTheDocument()
    expect(screen.getByText('Aprende mediante la práctica. Supera retos y desarrolla nuevas habilidades.')).toBeInTheDocument()
    expect(screen.getByText('LEARN · PRACTICE · EVOLVE')).toBeInTheDocument()
    expect(screen.getByText('Continúa tu aprendizaje en RootQuest.')).toBeInTheDocument()
    expect(screen.getByLabelText('Correo electrónico')).toHaveAttribute('type', 'email')
    expect(screen.getByLabelText('Contraseña')).toHaveAttribute('type', 'password')
    expect(screen.getByRole('button', { name: 'Iniciar sesión' })).toHaveAttribute('type', 'submit')
    expect(screen.getByRole('link', { name: 'Crear cuenta' })).toHaveAttribute('href', '/registro')
    expect(screen.getByRole('link', { name: 'Seguir como invitado' })).toHaveAttribute('href', '/laboratorio')
  })

  it('no ofrece recuperación de contraseña, OAuth ni 2FA', async () => {
    await renderLogin()
    expect(screen.queryByText(/olvidaste/i)).toBeNull()
    expect(screen.queryByText(/recuperar/i)).toBeNull()
    expect(screen.queryByText(/google|github|oauth|2fa|dos factores/i)).toBeNull()
  })

  it('valida en línea con aria-invalid y aria-describedby, sin llamar al servidor', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi(LOGIN_OK)
    await renderLogin()

    await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))

    const email = screen.getByLabelText('Correo electrónico')
    const password = screen.getByLabelText('Contraseña')
    expect(email).toHaveAttribute('aria-invalid', 'true')
    expect(password).toHaveAttribute('aria-invalid', 'true')
    expect(email).toHaveAccessibleDescription('Escribe tu correo electrónico.')
    expect(password).toHaveAccessibleDescription('Escribe tu contraseña.')
    expect(loginCalls(fetchMock)).toHaveLength(0)
  })

  it('rechaza un correo con formato incorrecto', async () => {
    const user = userEvent.setup()
    await renderLogin()
    await user.type(screen.getByLabelText('Correo electrónico'), 'ana@ejemplo')
    await user.type(screen.getByLabelText('Contraseña'), 'x')
    await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))
    expect(screen.getByLabelText('Correo electrónico')).toHaveAccessibleDescription(
      'Revisa el formato del correo electrónico.',
    )
  })

  it('el botón Mostrar/Ocultar alterna la contraseña', async () => {
    const user = userEvent.setup()
    await renderLogin()
    const password = screen.getByLabelText('Contraseña')
    expect(password).toHaveAttribute('type', 'password')

    await user.click(screen.getByRole('button', { name: 'Mostrar' }))
    expect(password).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Ocultar' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Ocultar' }))
    expect(password).toHaveAttribute('type', 'password')
  })

  it('con credenciales válidas redirige a next', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi(LOGIN_OK)
    const router = await renderLogin('/acceso?next=%2Fperfil')

    await user.type(screen.getByLabelText('Correo electrónico'), 'Ana@Example.com ')
    await user.type(screen.getByLabelText('Contraseña'), 'contraseña-larga')
    await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/perfil'))
    const [, init] = loginCalls(fetchMock)[0] ?? []
    expect(JSON.parse(String(init?.body))).toEqual({ email: 'ana@example.com', password: 'contraseña-larga' })
  })

  it('sin next válido vuelve a Inicio, aunque next sea una URL externa', async () => {
    const user = userEvent.setup()
    const router = await renderLogin('/acceso?next=%2F%2Fevil.example')
    await user.type(screen.getByLabelText('Correo electrónico'), 'ana@example.com')
    await user.type(screen.getByLabelText('Contraseña'), 'contraseña-larga')
    await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
  })

  it.each([
    ['invalid_credentials', 'Correo o contraseña incorrectos.'],
    ['account_disabled', 'Esta cuenta está desactivada. No puedes iniciar sesión con ella.'],
    ['auth_rate_limited', 'Has hecho demasiados intentos. Espera unos minutos y vuelve a intentarlo.'],
  ])('muestra el error %s en role="alert"', async (code, message) => {
    const user = userEvent.setup()
    mockApi({ ...LOGIN_OK, 'POST /auth/login': () => apiError(code, 401) })
    await renderLogin()
    await user.type(screen.getByLabelText('Correo electrónico'), 'ana@example.com')
    await user.type(screen.getByLabelText('Contraseña'), 'mal-password-x')
    await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(screen.getByRole('button', { name: 'Iniciar sesión' })).toBeEnabled()
  })

  it('la ruta de acceso no usa la barra lateral y enlaza a Crear cuenta conservando next', async () => {
    mockApi(LOGIN_OK)
    await renderLogin('/acceso?next=%2Fperfil')
    expect(screen.queryByRole('navigation')).toBeNull()
    const create = screen.getByRole('link', { name: 'Crear cuenta' })
    expect(create).toHaveAttribute('href', '/registro?next=%2Fperfil')
    expect(within(screen.getByRole('form', { name: 'Iniciar sesión' })).getByLabelText('Contraseña')).toBeInTheDocument()
  })
})
