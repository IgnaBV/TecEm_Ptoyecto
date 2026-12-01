import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { degradedResponse, healthyResponse, jsonResponse, mockFetch } from '../test/fixtures.ts'
import { routes } from './routes.tsx'

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
}

describe('router', () => {
  let fetchMock: ReturnType<typeof mockFetch>

  beforeEach(() => {
    fetchMock = mockFetch(async () => jsonResponse(healthyResponse))
  })

  it('renderiza Inicio en / con el hero, los CTA y la ventana health.exe', async () => {
    renderAt('/')
    expect(
      await screen.findByRole('heading', { level: 1, name: /Entiende tu computadora, ventana por ventana/ }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Estado del backend' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Explorar misiones/ })).toHaveAttribute('href', '/misiones')
    expect(screen.getByRole('link', { name: /Abrir el laboratorio/ })).toHaveAttribute('href', '/laboratorio')
    expect(screen.getByText('Plan para una fase posterior')).toBeInTheDocument()
    expect(screen.getAllByRole('article')).toHaveLength(3)
  })

  it('comparte una única petición de health entre la cabecera y la Home', async () => {
    renderAt('/')
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('En línea'))
    expect(screen.getByTestId('header-backend-status')).toHaveTextContent('En línea')
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it.each([
    ['/laboratorio', 'Laboratorio', 'laboratorio.exe'],
    ['/misiones', 'Misiones', 'misiones.exe'],
    ['/ranking', 'Ranking', 'ranking.exe'],
    ['/progreso', 'Mi progreso', 'progreso.exe'],
    ['/laboratorio-ia', 'Laboratorio IA', 'laboratorio_ia.exe'],
  ])('renderiza %s como ventana provisional', async (path, title, process) => {
    renderAt(path)
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: title })).toHaveTextContent(process)
    expect(screen.getByText('Disponible en una fase posterior')).toBeInTheDocument()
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
    fetchMock.mockImplementation(async () => jsonResponse(degradedResponse, 503))
    renderAt('/ranking')
    const indicator = screen.getByTestId('header-backend-status')
    expect(indicator).toHaveTextContent('Comprobando')
    await waitFor(() => expect(indicator).toHaveTextContent('Degradado'))
  })

  it('la cabecera muestra "Sin conexión" si el backend no responde', async () => {
    fetchMock.mockImplementation(async () => {
      throw new TypeError('Failed to fetch')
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
})
