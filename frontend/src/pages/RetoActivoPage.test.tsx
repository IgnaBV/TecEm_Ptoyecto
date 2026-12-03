import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { challengeAttempt } from '../test/classroomFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { defaultTutorReply, executeResponse, filesystem, sessionState } from '../test/labFixtures.ts'
import { FakeTerminal } from '../test/xtermMock.ts'
import type { ChallengeAttempt } from '../types/classroom.ts'
import { RetoActivoPage } from './RetoActivoPage.tsx'

const ENV = 'env-1'

interface Fake {
  attempt: ChallengeAttempt
  calls: string[]
}
let fake: Fake

const done = (both: boolean) => [
  { key: 'o01', description: 'Crea la carpeta empresa/archivo', completed: true },
  { key: 'o02', description: 'Mueve el informe', completed: both },
]

function install() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input)).pathname.replace('/api/v1', '')
      const method = init?.method ?? 'GET'
      fake.calls.push(`${method} ${path}`)
      if (path === '/challenge-attempts/att-1' && method === 'GET') return jsonResponse(fake.attempt)
      if (path === `/lab/sessions/${ENV}`) return jsonResponse(sessionState(ENV))
      if (path === `/lab/sessions/${ENV}/filesystem`) return jsonResponse(filesystem())
      if (path === `/lab/sessions/${ENV}/history`) return jsonResponse({ total: 0, limit: 50, offset: 0, items: [] })
      if (path.startsWith(`/lab/sessions/${ENV}/tutor/`)) return defaultTutorReply(path.slice(`/lab/sessions/${ENV}`.length))
      if (path === '/challenge-attempts/att-1/execute') {
        return jsonResponse({
          execution: executeResponse({ command: 'mv informe.txt archivo', parsed: null }),
          objectives: done(true),
          objectives_completed: 2,
          objectives_total: 2,
        })
      }
      if (path === '/challenge-attempts/att-1/validate') {
        fake.attempt = { ...fake.attempt, status: 'completed', lab_session_id: null, objectives: done(true), objectives_completed: 2, points_awarded: 600 }
        return jsonResponse({
          completed: true,
          attempt: fake.attempt,
          award: { base_points: 500, autonomy_points: 100, adaptive_points: 0, total: 600, first_completion: true, adaptive_status: null, predicted_attempts: null },
        })
      }
      if (path === '/challenge-attempts/att-1/hint') {
        fake.attempt = { ...fake.attempt, hints: ['Usa mv.'] }
        return jsonResponse(fake.attempt)
      }
      return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    }),
  )
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/clases/cls-1/intentos/att-1']}>
      <Routes>
        <Route path="/clases/:classId/intentos/:attemptId" element={<RetoActivoPage />} />
        <Route path="/clases/:classId" element={<p>Clase de prueba</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

async function typeLine(line: string) {
  const term = FakeTerminal.latest()
  await act(async () => {
    for (const char of line) term.type(char)
    term.type('\r')
  })
}

beforeEach(() => {
  FakeTerminal.reset()
  vi.stubGlobal(
    'matchMedia',
    (query: string) => ({ matches: false, media: query, addEventListener: () => {}, removeEventListener: () => {} }) as unknown as MediaQueryList,
  )
  fake = { attempt: challengeAttempt(), calls: [] }
  install()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('RetoActivoPage (Fase 8.2)', () => {
  it('ejecuta en el entorno del reto, valida solo al cumplir todo y muestra los puntos', async () => {
    renderPage()
    expect(await screen.findByRole('heading', { level: 1, name: 'Organiza la empresa' })).toBeInTheDocument()
    await screen.findByRole('region', { name: 'reto.exe' })
    await screen.findByRole('treeitem', { name: 'readme.txt' })
    expect(screen.getByText('Objetivos 1/2')).toBeInTheDocument()

    await typeLine('mv informe.txt archivo')
    expect(await screen.findByRole('dialog', { name: '¡Reto completado!' })).toBeInTheDocument()
    expect(screen.getByText('600')).toBeInTheDocument()
    expect(fake.calls).toContain('POST /challenge-attempts/att-1/execute')
    expect(fake.calls.filter((c) => c.endsWith('/validate'))).toHaveLength(1)
    // Nunca usa la API del laboratorio libre para ejecutar.
    expect(fake.calls.some((c) => c === `POST /lab/sessions/${ENV}/execute`)).toBe(false)

    await userEvent.click(screen.getByRole('button', { name: 'Volver a la clase' }))
    expect(await screen.findByText('Clase de prueba')).toBeInTheDocument()
  })

  it('pide pistas y oculta el tutor cuando el docente lo desactiva', async () => {
    fake.attempt = challengeAttempt({ tutor: 'off' })
    renderPage()
    await screen.findByRole('region', { name: 'reto.exe' })
    expect(screen.queryByRole('button', { name: 'Tutor' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(await screen.findByText('Usa mv.')).toBeInTheDocument()
    await waitFor(() => expect(fake.calls.some((c) => c.includes('/tutor/'))).toBe(false))
  })

  it('un intento terminado no abre la terminal', async () => {
    fake.attempt = challengeAttempt({ status: 'expired', lab_session_id: null })
    renderPage()
    expect(await screen.findByText('Se agotó el tiempo de este intento.')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'terminal.exe' })).toBeNull()
  })
})
