import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { achievement, historyItem, levelInfo, progressOverview, ZERO_PERFORMANCE } from '../test/missionFixtures.ts'
import { ProgresoPage } from './ProgresoPage.tsx'

const FEATURE_REPORT = {
  ready: false,
  reason: 'insufficient_history',
  model_version: '2.0.0',
  features: {},
  compatibility: {},
  computed_at: '2026-12-01T12:00:00Z',
  history_window_end: null,
}

interface Backend {
  overview?: ReturnType<typeof progressOverview>
  achievements?: ReturnType<typeof achievement>[]
  history?: ReturnType<typeof historyItem>[]
  historyTotal?: number
  historyOffsets?: number[]
  fail?: boolean
}

/** Backend falso de progreso: sirve la primera página del historial y registra los offsets pedidos. */
function installProgress(backend: Backend) {
  return mockFetch(async (input: RequestInfo | URL) => {
    const url = new URL(String(input))
    const path = url.pathname.replace('/api/v1', '')
    if (backend.fail) return jsonResponse({ detail: { code: 'internal_error', message: 'Fallo de progreso' } }, 500)
    if (path === '/progress/me') return jsonResponse(backend.overview ?? progressOverview())
    if (path === '/progress/me/achievements') {
      return jsonResponse({ items: backend.achievements ?? [achievement()] })
    }
    if (path === '/progress/me/history') {
      const offset = Number(url.searchParams.get('offset') ?? '0')
      backend.historyOffsets?.push(offset)
      const all = backend.history ?? [historyItem()]
      const total = backend.historyTotal ?? all.length
      return jsonResponse({ total, items: offset === 0 ? all : [historyItem({ attempt_id: 'att-h2', mission_title: 'Explorador' })] })
    }
    if (path === '/progress/me/performance') {
      return jsonResponse({ summary: ZERO_PERFORMANCE, adaptive_features: FEATURE_REPORT })
    }
    return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
  })
}

const renderPage = () => render(<ProgresoPage />)

describe('ProgresoPage: nivel', () => {
  it('muestra nivel, XP total, barra accesible y los XP que faltan', async () => {
    installProgress({ overview: progressOverview({ xp_total: 300, level: levelInfo({ progress: 0.33, xp_to_next: 200, level: 2 }) }) })
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: 'Mi progreso' })).toBeInTheDocument()
    expect(screen.getByText('Nivel 2 · Explorador')).toBeInTheDocument()
    expect(screen.getByText('XP total: 300')).toBeInTheDocument()

    const bar = screen.getByRole('progressbar', { name: 'Progreso hacia el siguiente nivel' })
    expect(bar).toHaveAttribute('aria-valuenow', '33')
    expect(bar).toHaveAttribute('aria-valuemin', '0')
    expect(bar).toHaveAttribute('aria-valuemax', '100')
    expect(screen.getByText('Te faltan 200 XP para Operador.')).toBeInTheDocument()
  })

  it('sin título del siguiente nivel usa el número de nivel como respaldo', async () => {
    installProgress({
      overview: progressOverview({ level: levelInfo({ level: 2, next_level_title: null, xp_to_next: 200 }) }),
    })
    renderPage()
    expect(await screen.findByText('Te faltan 200 XP para el nivel 3.')).toBeInTheDocument()
  })

  it('en el nivel máximo muestra "Nivel máximo alcanzado" con la barra completa', async () => {
    installProgress({
      overview: progressOverview({
        xp_total: 2000,
        level: levelInfo({
          level: 6,
          title: 'Maestro de terminal',
          next_level_xp: null,
          next_level_title: null,
          xp_to_next: null,
          progress: 1,
          is_max: true,
        }),
      }),
    })
    renderPage()
    expect(await screen.findByText('Nivel máximo alcanzado')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Progreso hacia el siguiente nivel' })).toHaveAttribute(
      'aria-valuenow',
      '100',
    )
    expect(screen.queryByText(/Te faltan/)).toBeNull()
  })
})

describe('ProgresoPage: rendimiento y nulos', () => {
  it('los valores null se muestran como "—" y la tasa no se calcula en el cliente', async () => {
    installProgress({ overview: progressOverview({ performance: { ...ZERO_PERFORMANCE, command_success_rate: null, average_completion_seconds: null } }) })
    renderPage()
    const rate = await screen.findByText('Comandos correctos')
    expect(rate.parentElement).toHaveTextContent('—')
    expect(screen.getByText('Tiempo medio por misión').parentElement).toHaveTextContent('—')
  })

  it('muestra la tasa que llega del backend como porcentaje', async () => {
    installProgress({
      overview: progressOverview({ performance: { ...ZERO_PERFORMANCE, command_success_rate: 0.75, average_completion_seconds: 125 } }),
    })
    renderPage()
    const rate = await screen.findByText('Comandos correctos')
    expect(rate.parentElement).toHaveTextContent('75 %')
    expect(screen.getByText('Tiempo medio por misión').parentElement).toHaveTextContent('2 min 5 s')
  })
})

describe('ProgresoPage: logros', () => {
  it('marca los obtenidos con fecha y atenúa los pendientes', async () => {
    installProgress({
      achievements: [
        achievement({ id: 'primer-paso', title: 'Primer paso', earned: true, earned_at: '2026-12-01T10:00:00Z' }),
        achievement({ id: 'constancia', title: 'Constancia', description: 'Tres días', earned: false, earned_at: null }),
      ],
    })
    renderPage()
    const earned = await screen.findByText('Primer paso')
    const earnedItem = earned.closest('li')
    expect(earnedItem).toHaveAttribute('data-earned', 'true')
    expect(within(earnedItem as HTMLElement).getByText(/Obtenido el/)).toBeInTheDocument()

    const pending = screen.getByText('Constancia').closest('li')
    expect(pending).toHaveAttribute('data-earned', 'false')
    expect(pending).toHaveClass('opacity-50')
    expect(within(pending as HTMLElement).getByText('Pendiente')).toBeInTheDocument()
    expect(screen.getByText('Obtenidos: 1/2')).toBeInTheDocument()
  })
})

describe('ProgresoPage: historial', () => {
  it('lista los intentos con su estado, tiempo y pistas, y carga más con paginación', async () => {
    const user = userEvent.setup()
    const offsets: number[] = []
    installProgress({
      history: [historyItem({ mission_title: 'Primera terminal', elapsed_seconds: 120, hints_used: 1 })],
      historyTotal: 2,
      historyOffsets: offsets,
    })
    renderPage()
    expect(await screen.findByText('Primera terminal')).toBeInTheDocument()
    expect(screen.getByText('2 min 0 s')).toBeInTheDocument()
    expect(screen.getByText('Completada')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Cargar más' }))
    expect(await screen.findByText('Explorador')).toBeInTheDocument()
    expect(offsets).toEqual([0, 1])
    expect(screen.queryByRole('button', { name: 'Cargar más' })).toBeNull()
  })

  it('sin intentos invita a empezar una misión', async () => {
    installProgress({ history: [], historyTotal: 0 })
    renderPage()
    expect(await screen.findByText(/Todavía no tienes intentos/)).toBeInTheDocument()
  })
})

describe('ProgresoPage: carga y errores', () => {
  it('muestra el error de carga con reintento', async () => {
    installProgress({ fail: true })
    renderPage()
    expect(await screen.findByRole('alert')).toHaveTextContent('Fallo de progreso')
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
