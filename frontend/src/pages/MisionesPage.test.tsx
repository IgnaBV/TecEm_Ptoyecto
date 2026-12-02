import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router'
import { apiError, mockApi } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { attemptView, catalog, missionSummary } from '../test/missionFixtures.ts'
import { MisionesPage } from './MisionesPage.tsx'

function renderCatalog() {
  render(
    <MemoryRouter initialEntries={['/misiones']}>
      <Routes>
        <Route path="/misiones" element={<MisionesPage />} />
        <Route path="/misiones/activa" element={<p>Misión activa de prueba</p>} />
        <Route path="/acceso" element={<p>Acceso de prueba</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

const card = (title: string) => screen.getByRole('article', { name: title })

describe('MisionesPage: catálogo', () => {
  it('muestra capítulos, estados con texto, progreso y acciones para un estudiante', async () => {
    mockApi({
      'GET /missions': () =>
        jsonResponse(
          catalog({
            progress: { completed: 1, total: 12 },
            chapters: [
              {
                chapter: 1,
                title: 'Primeros pasos',
                missions: [
                  missionSummary({ id: 'm01-primera-terminal', title: 'Primera terminal', status: 'completed' }),
                  missionSummary({
                    id: 'm02-explorador',
                    title: 'Explorador',
                    position: 2,
                    status: 'in_progress',
                  }),
                  missionSummary({
                    id: 'm03-navegacion',
                    title: 'Navegación',
                    position: 3,
                    status: 'available',
                  }),
                  missionSummary({
                    id: 'm04-lectura',
                    title: 'Lectura',
                    position: 4,
                    status: 'locked',
                    prerequisites: [{ id: 'm03-navegacion', title: 'Navegación', completed: false }],
                  }),
                ],
              },
            ],
          }),
        ),
    })
    renderCatalog()

    expect(await screen.findByRole('heading', { level: 1, name: 'Misiones' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: 'Primeros pasos' })).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Progreso general de misiones' })).toHaveAttribute(
      'aria-valuenow',
      '1',
    )
    expect(screen.getByText('Progreso general: 1/12 misiones')).toBeInTheDocument()

    expect(within(card('Primera terminal')).getByText('Completada')).toBeInTheDocument()
    expect(within(card('Primera terminal')).getByRole('button', { name: 'Repetir' })).toBeInTheDocument()
    expect(within(card('Explorador')).getByRole('button', { name: 'Continuar' })).toBeInTheDocument()
    expect(within(card('Navegación')).getByText('Disponible')).toBeInTheDocument()
    expect(within(card('Navegación')).getByRole('button', { name: 'Iniciar' })).toBeInTheDocument()
  })

  it('una misión bloqueada explica el prerrequisito y no tiene botón de inicio', async () => {
    mockApi({
      'GET /missions': () =>
        jsonResponse(
          catalog({
            chapters: [
              {
                chapter: 1,
                title: 'Primeros pasos',
                missions: [
                  missionSummary({
                    id: 'm04-lectura',
                    title: 'Lectura',
                    status: 'locked',
                    prerequisites: [{ id: 'm03-navegacion', title: 'Navegación', completed: false }],
                  }),
                ],
              },
            ],
          }),
        ),
    })
    renderCatalog()
    const locked = await screen.findByRole('article', { name: 'Lectura' })
    expect(within(locked).getByText('Bloqueada')).toBeInTheDocument()
    expect(within(locked).getByText('Navegación')).toBeInTheDocument()
    expect(within(locked).getByText(/Completa antes:/)).toBeInTheDocument()
    expect(within(locked).queryByRole('button')).toBeNull()
  })

  it('un invitado ve el catálogo sin estado y con aviso para iniciar sesión', async () => {
    mockApi({
      'GET /missions': () =>
        jsonResponse(catalog({ authenticated: false, progress: null, chapters: [{ chapter: 1, title: 'Primeros pasos', missions: [missionSummary({ status: null })] }] })),
    })
    renderCatalog()
    expect(
      await screen.findByText('Inicia sesión para empezar misiones y guardar tu progreso.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ir a acceso' })).toHaveAttribute('href', '/acceso?next=%2Fmisiones')
    expect(screen.queryByRole('progressbar')).toBeNull()
    expect(screen.getByRole('link', { name: 'Iniciar' })).toHaveAttribute('href', '/acceso?next=%2Fmisiones')
  })

  it('muestra error de carga con reintento', async () => {
    const user = userEvent.setup()
    let calls = 0
    mockApi({
      'GET /missions': () => {
        calls += 1
        return calls === 1 ? apiError('internal_error', 500, 'Fallo temporal') : jsonResponse(catalog())
      },
    })
    renderCatalog()
    expect(await screen.findByRole('alert')).toHaveTextContent('Fallo temporal')
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('heading', { level: 2, name: 'Primeros pasos' })).toBeInTheDocument()
  })
})

describe('MisionesPage: inicio de misiones', () => {
  it('iniciar una misión llama a start y navega a /misiones/activa', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /missions': () => jsonResponse(catalog()),
      'POST /missions/m01-primera-terminal/start': () => jsonResponse(attemptView(), 201),
    })
    renderCatalog()
    await user.click(await screen.findByRole('button', { name: 'Iniciar' }))
    expect(await screen.findByText('Misión activa de prueba')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url, init]) => String(url).endsWith('/start') && init?.method === 'POST')).toBe(true)
  })

  it('409 active_attempt_exists ofrece continuar la misión activa', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /missions': () => jsonResponse(catalog()),
      'POST /missions/m01-primera-terminal/start': () =>
        jsonResponse(
          {
            detail: {
              code: 'active_attempt_exists',
              message: 'Ya tienes una misión en curso.',
              active_attempt_id: 'att-9',
              mission_id: 'm03-navegacion',
            },
          },
          409,
        ),
    })
    renderCatalog()
    await user.click(await screen.findByRole('button', { name: 'Iniciar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes una misión en curso' })
    await user.click(within(dialog).getByRole('button', { name: 'Continuar la misión activa' }))
    expect(await screen.findByText('Misión activa de prueba')).toBeInTheDocument()
  })

  it('409 permite abandonar la activa y empezar la nueva', async () => {
    const user = userEvent.setup()
    let started = false
    const fetchMock = mockApi({
      'GET /missions': () => jsonResponse(catalog()),
      'POST /missions/m01-primera-terminal/start': () => {
        if (started) return jsonResponse(attemptView(), 201)
        started = true
        return jsonResponse(
          {
            detail: {
              code: 'active_attempt_exists',
              message: 'Ya tienes una misión en curso.',
              active_attempt_id: 'att-9',
              mission_id: 'm03-navegacion',
            },
          },
          409,
        )
      },
      'POST /missions/attempts/att-9/abandon': () => jsonResponse(attemptView({ status: 'abandoned' })),
    })
    renderCatalog()
    await user.click(await screen.findByRole('button', { name: 'Iniciar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes una misión en curso' })
    await user.click(within(dialog).getByRole('button', { name: /Abandonarla y empezar la nueva/ }))

    expect(await screen.findByText('Misión activa de prueba')).toBeInTheDocument()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/attempts/att-9/abandon'))).toBe(true),
    )
  })

  it('403 mission_locked muestra el motivo sin abrir el intento', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /missions': () => jsonResponse(catalog()),
      'POST /missions/m01-primera-terminal/start': () =>
        jsonResponse({ detail: { code: 'mission_locked', message: 'Completa antes la misión anterior.' } }, 403),
    })
    renderCatalog()
    await user.click(await screen.findByRole('button', { name: 'Iniciar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Completa antes la misión anterior.')
    expect(screen.queryByText('Misión activa de prueba')).toBeNull()
  })
})
