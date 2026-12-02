import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { adaptiveOverview, rankingEntry, rankingResponse } from '../test/rankingFixtures.ts'
import { RankingPage } from './RankingPage.tsx'

interface Backend {
  ranking?: ReturnType<typeof rankingResponse>
  adaptiveFails?: boolean
  rankingFails?: boolean
  offsets?: number[]
}

function install(backend: Backend) {
  return mockFetch(async (input: RequestInfo | URL) => {
    const url = new URL(String(input))
    const path = url.pathname.replace('/api/v1', '')
    if (path === '/ranking') {
      if (backend.rankingFails) return jsonResponse({ detail: { code: 'internal_error', message: 'Fallo' } }, 500)
      const offset = Number(url.searchParams.get('offset') ?? '0')
      backend.offsets?.push(offset)
      const base = backend.ranking ?? rankingResponse()
      return jsonResponse(
        offset === 0 ? base : { ...base, items: [rankingEntry({ position: 4, username: 'dani', display_name: 'Dani Sol', xp_total: 50 })] },
      )
    }
    if (path === '/progress/me/adaptive') {
      if (backend.adaptiveFails) return jsonResponse({ detail: { code: 'internal_error', message: 'Fallo' } }, 500)
      return jsonResponse(adaptiveOverview())
    }
    return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
  })
}

const renderPage = () =>
  render(
    <MemoryRouter>
      <RankingPage />
    </MemoryRouter>,
  )

describe('RankingPage', () => {
  it('muestra esqueletos mientras carga y luego el podio, mi posición y la tabla', async () => {
    install({})
    renderPage()
    expect(screen.getByRole('status')).toHaveTextContent('Cargando el ranking…')
    expect(await screen.findByRole('list', { name: 'Podio' })).toBeInTheDocument()
    expect(screen.getByText('Puesto 2 de 3')).toBeInTheDocument()
    expect(screen.getByText('Te faltan 200 XP para subir un puesto.')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Posición relativa en el ranking' })).toHaveAttribute('aria-valuenow', '50')
    const table = screen.getByRole('table', { name: 'Clasificación de estudiantes' })
    expect(table.querySelector('tr[aria-current="true"]')).toHaveTextContent('Beto Ruiz')
  })

  it('nunca muestra correos ni ids internos', async () => {
    install({})
    renderPage()
    await screen.findByRole('list', { name: 'Podio' })
    expect(document.body.textContent).not.toMatch(/@example|user_id/)
  })

  it('muestra el panel adaptativo con la bonificación estimada', async () => {
    install({})
    renderPage()
    expect(await screen.findByRole('heading', { name: 'Gamificación adaptativa' })).toBeInTheDocument()
    expect(screen.getByText('+20')).toBeInTheDocument()
    expect(screen.getByText('Bonificaciones obtenidas: +25 XP')).toBeInTheDocument()
  })

  it('si falla la bonificación, el ranking se muestra igual', async () => {
    install({ adaptiveFails: true })
    renderPage()
    expect(await screen.findByRole('list', { name: 'Podio' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Gamificación adaptativa' })).toBeNull()
  })

  it('muestra un error con Reintentar y recupera la página', async () => {
    const backend: Backend = { rankingFails: true }
    install(backend)
    const user = userEvent.setup()
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cargar el ranking')
    backend.rankingFails = false
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('list', { name: 'Podio' })).toBeInTheDocument()
  })

  it('pagina con "Ver más" pidiendo el siguiente offset', async () => {
    const offsets: number[] = []
    install({ ranking: rankingResponse({ total: 4 }), offsets })
    const user = userEvent.setup()
    renderPage()
    await user.click(await screen.findByRole('button', { name: 'Ver más' }))
    expect((await screen.findAllByText('Dani Sol')).length).toBeGreaterThan(0)
    expect(offsets).toEqual([0, 3])
    expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
  })

  it('muestra un aviso cuando el ranking está vacío', async () => {
    install({ ranking: rankingResponse({ total: 0, items: [], me: null }) })
    renderPage()
    expect(await screen.findByText('Todavía no hay estudiantes en el ranking.')).toBeInTheDocument()
  })
})
