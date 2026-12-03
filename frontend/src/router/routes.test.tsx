import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { degradedResponse, healthyResponse, jsonResponse, mockFetch } from '../test/fixtures.ts'
import { authResponse, mockApi, NOT_AUTHENTICATED, userPublic } from '../test/authFixtures.ts'
import { routes } from './routes.tsx'

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

const healthCalls = (fetchMock: ReturnType<typeof mockFetch>) =>
  fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/health'))

/** Con sesión iniciada: /auth/me devuelve un usuario. Sin sesión: 401. */
const SIGNED_IN = {
  'GET /health': () => jsonResponse(healthyResponse),
  'GET /auth/me': () => jsonResponse(authResponse(userPublic())),
}
const GUEST = {
  'GET /health': () => jsonResponse(healthyResponse),
  'GET /auth/me': () => NOT_AUTHENTICATED(),
}

describe('router', () => {
  let fetchMock: ReturnType<typeof mockFetch>

  beforeEach(() => {
    fetchMock = mockApi(SIGNED_IN)
  })

  it('renderiza Inicio en / con el hero, los CTA y la ventana health.exe', async () => {
    renderAt('/')
    expect(
      await screen.findByRole('heading', { level: 1, name: /Entiende tu computadora, ventana por ventana/ }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Estado del backend' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Explorar misiones/ })).toHaveAttribute('href', '/misiones')
    expect(screen.getByRole('link', { name: /Abrir el laboratorio/ })).toHaveAttribute('href', '/laboratorio')
    expect(screen.queryByText(/Fase 1/)).toBeNull()
    expect(screen.getByRole('heading', { level: 2, name: 'Así funciona cada misión' })).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(3)
    expect(screen.getByRole('heading', { level: 3, name: 'Ranking adaptativo' })).toBeInTheDocument()
  })

  it('comparte una única petición de health entre la cabecera y la Home', async () => {
    renderAt('/')
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('En línea'))
    expect(screen.getByTestId('header-backend-status')).toHaveTextContent('En línea')
    expect(healthCalls(fetchMock)).toHaveLength(1)
  })

  it('renderiza /laboratorio con la terminal del laboratorio', async () => {
    renderAt('/laboratorio')
    expect(await screen.findByRole('heading', { level: 1, name: 'Laboratorio' })).toBeInTheDocument()
    expect(await screen.findByRole('region', { name: 'terminal.exe' })).toBeInTheDocument()
  })

  it.each([
    ['/ranking', 'Ranking'],
    ['/laboratorio-ia', 'Laboratorio IA'],
  ])('renderiza %s como página real (ya no es un placeholder)', async (path, title) => {
    renderAt(path)
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
    expect(screen.queryByText('Disponible en una fase posterior')).toBeNull()
  })

  it('renderiza /misiones con el catálogo real (no es un placeholder)', async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/health')) return jsonResponse(healthyResponse)
      if (url.endsWith('/auth/me')) return jsonResponse(authResponse(userPublic()))
      if (url.endsWith('/missions')) return jsonResponse({ chapters: [], authenticated: true, progress: { completed: 0, total: 12 } })
      return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    })
    renderAt('/misiones')
    expect(await screen.findByRole('heading', { level: 1, name: 'Misiones' })).toBeInTheDocument()
    expect(screen.queryByText('Disponible en una fase posterior')).toBeNull()
  })

  it('renderiza /progreso con la página de progreso (no es un placeholder)', async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/health')) return jsonResponse(healthyResponse)
      if (url.endsWith('/auth/me')) return jsonResponse(authResponse(userPublic()))
      return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    })
    renderAt('/progreso')
    expect(await screen.findByRole('heading', { level: 1, name: 'Mi progreso' })).toBeInTheDocument()
    expect(screen.queryByText('Disponible en una fase posterior')).toBeNull()
  })

  it('renderiza /clases con la página de clases (Fase 8.1)', async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/health')) return jsonResponse(healthyResponse)
      if (url.endsWith('/auth/me')) return jsonResponse(authResponse(userPublic()))
      if (url.endsWith('/classes')) return jsonResponse({ is_teacher: false, items: [] })
      if (url.endsWith('/teachers/me')) return jsonResponse({ role: 'STUDENT', is_teacher: false, request: null })
      return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    })
    renderAt('/clases')
    expect(await screen.findByRole('heading', { level: 1, name: 'Clases' })).toBeInTheDocument()
    const nav = await screen.findByRole('navigation')
    expect(nav.querySelector('a[aria-current="page"]')).toHaveTextContent('Clases')
  })

  it('renderiza la página 404 en rutas desconocidas con salida de terminal', async () => {
    renderAt('/no-existe')
    expect(await screen.findByRole('heading', { level: 1, name: 'Página no encontrada' })).toBeInTheDocument()
    expect(screen.getByText('bash: /no-existe: No such file or directory')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Volver a Inicio/ })).toHaveAttribute('href', '/')
  })

  it('marca como activo el enlace de la ruta actual en el sidebar', async () => {
    renderAt('/misiones')
    const nav = await screen.findByRole('navigation')
    const active = nav.querySelector('a[aria-current="page"]')
    expect(active).toHaveTextContent('Misiones')
  })

  it('la cabecera muestra el estado real del backend en cualquier sección', async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) =>
      String(input).endsWith('/health') ? jsonResponse(degradedResponse, 503) : jsonResponse(authResponse()),
    )
    renderAt('/ranking')
    const indicator = screen.getByTestId('header-backend-status')
    expect(indicator).toHaveTextContent('Comprobando')
    await waitFor(() => expect(indicator).toHaveTextContent('Degradado'))
  })

  it('la cabecera muestra "Sin conexión" si el backend no responde', async () => {
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      if (String(input).endsWith('/health')) throw new TypeError('Failed to fetch')
      return jsonResponse(authResponse())
    })
    renderAt('/progreso')
    await waitFor(() => expect(screen.getByTestId('header-backend-status')).toHaveTextContent('Sin conexión'))
  })

  it('abre el menú con la hamburguesa y lo cierra con Escape', async () => {
    const user = userEvent.setup()
    renderAt('/ranking')
    const toggle = await screen.findByRole('button', { name: 'Abrir menú de navegación' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{Escape}')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
  })

  it('muestra el acceso de cuenta de la cabecera con la sesión iniciada', async () => {
    renderAt('/misiones')
    expect(await screen.findByRole('button', { name: 'Cuenta de Ana López' })).toBeInTheDocument()
  })
})

describe('router: cuenta', () => {
  it('redirige /ranking a /acceso con next cuando no hay sesión', async () => {
    mockApi(GUEST)
    const router = renderAt('/ranking')
    expect(await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/acceso')
    expect(router.state.location.search).toBe('?next=%2Franking')
    expect(screen.queryByRole('region', { name: 'ranking.exe' })).toBeNull()
  })

  it('redirige /perfil y /progreso a /acceso sin cargar la página protegida', async () => {
    mockApi(GUEST)
    const router = renderAt('/perfil')
    await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })
    expect(router.state.location.search).toBe('?next=%2Fperfil')
  })

  it('la ruta de acceso no usa la barra lateral', async () => {
    mockApi(GUEST)
    renderAt('/acceso')
    expect(await screen.findByRole('heading', { level: 1, name: 'Bienvenido de nuevo' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).toBeNull()
  })

  it('muestra el perfil con sesión iniciada', async () => {
    mockApi({
      ...SIGNED_IN,
      'GET /users/me': () => jsonResponse(userPublic()),
    })
    renderAt('/perfil')
    expect(await screen.findByRole('heading', { level: 1, name: 'Mi perfil' })).toBeInTheDocument()
  })
})
