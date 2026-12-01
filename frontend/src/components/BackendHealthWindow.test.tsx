import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { degradedResponse, healthyResponse, jsonResponse, mockFetch } from '../test/fixtures.ts'
import { BackendHealthProvider } from './BackendHealthProvider.tsx'
import { BackendHealthWindow } from './BackendHealthWindow.tsx'

function renderWindow() {
  render(
    <BackendHealthProvider>
      <BackendHealthWindow />
    </BackendHealthProvider>,
  )
}

describe('BackendHealthWindow', () => {
  it('muestra "En línea" y los datos reales del backend como salida de terminal', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(healthyResponse))

    renderWindow()

    expect(screen.getByRole('region', { name: 'Estado del backend' })).toHaveTextContent('health.exe')
    expect(screen.getByTestId('backend-status')).toHaveTextContent('Comprobando')
    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('En línea'))

    const terminal = screen.getByTestId('terminal-block')
    expect(terminal).toHaveTextContent('user@rootquest:~$ curl /api/v1/health')
    expect(within(terminal).getByText('0.1.0')).toBeInTheDocument()
    expect(within(terminal).getByText('development')).toBeInTheDocument()
    expect(within(terminal).getByText(/Operativa \(sqlite\)/)).toBeInTheDocument()
    expect(terminal.querySelector('time')).toHaveAttribute('dateTime', healthyResponse.timestamp)
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeEnabled()
    expect(fetchMock.mock.calls[0]?.[0]).toBe('http://localhost:8000/api/v1/health')
  })

  it('muestra "Degradado" cuando el backend devuelve 503 con status degraded', async () => {
    mockFetch(async () => jsonResponse(degradedResponse, 503))

    renderWindow()

    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Degradado'))
    expect(screen.getByText(/Con errores/)).toBeInTheDocument()
  })

  it('muestra "Sin conexión" si el backend no está disponible y reintenta al pulsar el botón', async () => {
    let backendUp = false
    const fetchMock = mockFetch(async () => {
      if (!backendUp) throw new TypeError('Failed to fetch')
      return jsonResponse(healthyResponse)
    })
    const user = userEvent.setup()

    renderWindow()

    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('Sin conexión'))
    expect(screen.getByText(/No se pudo conectar con el backend/)).toBeInTheDocument()

    backendUp = true
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    await waitFor(() => expect(screen.getByTestId('backend-status')).toHaveTextContent('En línea'))
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2)
  })
})
