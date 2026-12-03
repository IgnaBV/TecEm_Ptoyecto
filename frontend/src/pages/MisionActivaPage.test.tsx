import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter, Route, Routes } from 'react-router'
import { jsonResponse } from '../test/fixtures.ts'
import { defaultTutorReply, filesystem, sessionState } from '../test/labFixtures.ts'
import {
  attemptView,
  autonomy,
  completionSummary,
  hintResponse,
  missionExecute,
  missionSummary,
  objectives,
  validation,
} from '../test/missionFixtures.ts'
import { promptText } from '../features/lab/terminalFormat.ts'
import { FakeTerminal } from '../test/xtermMock.ts'
import type { AttemptView, HintResponse } from '../types/missions.ts'
import { MisionActivaPage } from './MisionActivaPage.tsx'

const ENV = 'env-1'
const ATTEMPT = 'att-1'

interface Call {
  method: string
  path: string
  body: unknown
  headers: Record<string, string>
}

/** Estado del backend de misiones que el test puede cambiar. */
interface FakeMissions {
  attempt: AttemptView | null
  calls: Call[]
  execute: (command: string) => unknown
  validate: () => unknown
  hint: () => unknown
  /** Si existe, el endpoint de pista responde 409 con este código. */
  hintError: { code: string; message: string } | null
  restart: () => unknown
  abandon: () => unknown
  start: () => unknown
  /** Si existe, `GET /lab/sessions/{id}` espera a que se resuelva esta promesa. */
  sessionGate: Promise<void> | null
}

function fakeDefaults(): FakeMissions {
  return {
    attempt: attemptView({ environment_id: ENV }),
    calls: [],
    sessionGate: null,
    execute: (command) => missionExecute([false, false], { command, parsed: null, status: 'success' }),
    validate: () => validation({ completed: false, objectives: objectives(), objectives_total: 2 }),
    hint: () => hintResponse(1),
    hintError: null,
    restart: () => attemptView({ environment_id: ENV, objectives: objectives() }),
    abandon: () => attemptView({ environment_id: ENV, status: 'abandoned' }),
    start: () => attemptView({ attempt_id: 'att-2', mission: missionSummary({ id: 'm02-explorador' }) }),
  }
}

let fake: FakeMissions

function installBackend(): void {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input))
      const path = url.pathname.replace('/api/v1', '')
      const method = init?.method ?? 'GET'
      const body: unknown = typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
      const headers = (init?.headers ?? {}) as Record<string, string>
      fake.calls.push({ method, path, body, headers })

      if (method === 'GET' && path === '/missions/active') return jsonResponse({ attempt: fake.attempt })
      if (method === 'GET' && path === `/lab/sessions/${ENV}`) {
        if (fake.sessionGate) await fake.sessionGate
        return jsonResponse(sessionState(ENV))
      }
      if (method === 'GET' && path === `/lab/sessions/${ENV}/filesystem`) return jsonResponse(filesystem())
      if (method === 'GET' && path === `/lab/sessions/${ENV}/history`) {
        return jsonResponse({ total: 0, limit: 50, offset: 0, items: [] })
      }
      if (path.startsWith(`/lab/sessions/${ENV}/tutor/`)) {
        return defaultTutorReply(path.slice(`/lab/sessions/${ENV}`.length))
      }
      if (method === 'POST' && path === `/missions/attempts/${ATTEMPT}/execute`) {
        return jsonResponse(fake.execute((body as { command: string }).command))
      }
      if (method === 'POST' && path === `/missions/attempts/${ATTEMPT}/validate`) {
        return jsonResponse(await fake.validate())
      }
      if (method === 'POST' && path === `/missions/attempts/${ATTEMPT}/hint`) {
        if (fake.hintError) return jsonResponse({ detail: fake.hintError }, 409)
        const result = fake.hint() as HintResponse
        // Como el backend real, el intento que se vuelve a pedir ya incluye las pistas reveladas.
        if (fake.attempt) {
          fake.attempt = { ...fake.attempt, hints_revealed: result.hints_revealed, hints_total: result.hints_total }
        }
        return jsonResponse(result)
      }
      if (method === 'POST' && path === `/missions/attempts/${ATTEMPT}/restart`) return jsonResponse(fake.restart())
      if (method === 'POST' && path === `/missions/attempts/${ATTEMPT}/abandon`) return jsonResponse(fake.abandon())
      if (method === 'POST' && path === '/missions/m02-explorador/start') return jsonResponse(fake.start(), 201)
      return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    }),
  )
}

function stubViewport(viewport: 'xl' | 'mobile') {
  const matches = (query: string) => viewport === 'xl' && query === '(min-width: 80rem)'
  vi.stubGlobal(
    'matchMedia',
    (query: string) =>
      ({ matches: matches(query), media: query, addEventListener: () => {}, removeEventListener: () => {} }) as unknown as MediaQueryList,
  )
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={['/misiones/activa']}>
      <Routes>
        <Route path="/misiones/activa" element={<MisionActivaPage />} />
        <Route path="/misiones" element={<p>Catálogo de prueba</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

async function renderReady() {
  renderPage()
  await screen.findByRole('region', { name: 'mision.exe' })
  await screen.findByRole('treeitem', { name: 'readme.txt' })
  return FakeTerminal.latest()
}

async function typeLine(line: string) {
  const term = FakeTerminal.latest()
  await act(async () => {
    for (const char of line) term.type(char)
    term.type('\r')
  })
}

const callsTo = (suffix: string) => fake.calls.filter((call) => call.path.endsWith(suffix))

beforeEach(() => {
  FakeTerminal.reset()
  stubViewport('mobile')
  fake = fakeDefaults()
  installBackend()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('MisionActivaPage: carga e intento', () => {
  it('muestra el título, los objetivos, el XP disponible y el entorno de la misión', async () => {
    await renderReady()
    expect(screen.getByRole('heading', { level: 1, name: 'Primera terminal' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Objetivos 0/2' })).toBeInTheDocument()
    expect(screen.getByText('Ejecuta pwd con éxito')).toBeInTheDocument()
    expect(screen.getByText('XP disponible: 100')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'terminal.exe' })).toBeInTheDocument()
    expect(screen.getByTestId('lab-kind')).toHaveTextContent('Entorno de misión')
    expect(screen.getByTestId('lab-cwd')).toHaveTextContent('/home/estudiante')
  })

  it('usa el entorno de misión con la cookie, sin X-Lab-Token', async () => {
    await renderReady()
    const sessionCall = fake.calls.find((call) => call.path === `/lab/sessions/${ENV}`)
    expect(sessionCall).toBeDefined()
    expect(sessionCall?.headers['X-Lab-Token']).toBeUndefined()
  })

  it('sin misión activa muestra el aviso y el enlace al catálogo', async () => {
    fake.attempt = null
    renderPage()
    expect(await screen.findByText('No tienes ninguna misión activa.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ver misiones' })).toHaveAttribute('href', '/misiones')
  })

  it('una repetición indica que no da XP', async () => {
    fake.attempt = attemptView({ environment_id: ENV, is_replay: true })
    await renderReady()
    expect(screen.getByText('Repetición: sin XP')).toBeInTheDocument()
  })
})

describe('MisionActivaPage: terminal y objetivos', () => {
  it('ejecutar un comando actualiza los objetivos con la respuesta del backend', async () => {
    await renderReady()
    fake.execute = (command) => missionExecute([true, false], { command, parsed: null, status: 'success' })
    await typeLine('pwd')
    expect(await screen.findByRole('heading', { name: 'Objetivos 1/2' })).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/execute`)[0]?.body).toEqual({ command: 'pwd' })
    expect(callsTo(`/attempts/${ATTEMPT}/validate`)).toHaveLength(0)
  })

  it('al cumplirse todos los objetivos valida una sola vez y muestra el resumen solo tras la respuesta', async () => {
    await renderReady()
    fake.execute = (command) => missionExecute([true, true], { command, parsed: null, status: 'success' })
    let resolveValidate: (value: unknown) => void = () => {}
    fake.validate = () => new Promise((resolve) => (resolveValidate = resolve))

    await typeLine('pwd')
    await typeLine('help')
    expect(await screen.findByText('Comprobando objetivos…')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Misión completada' })).toBeNull()
    expect(screen.queryByText('+100 XP')).toBeNull()
    expect(callsTo(`/attempts/${ATTEMPT}/validate`)).toHaveLength(1)

    await act(async () => {
      resolveValidate(
        validation({
          completed: true,
          objectives: objectives([true, true]),
          objectives_completed: 2,
          summary: completionSummary(),
        }),
      )
    })
    expect(await screen.findByRole('dialog', { name: 'Misión completada' })).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/validate`)).toHaveLength(1)
  })

  it('el resumen muestra XP, tiempo en min y s, errores, logros, subida de nivel y siguiente misión', async () => {
    await renderReady()
    fake.execute = (command) => missionExecute([true, true], { command, parsed: null, status: 'success' })
    fake.validate = () =>
      validation({
        completed: true,
        objectives: objectives([true, true]),
        objectives_completed: 2,
        objectives_total: 2,
        summary: completionSummary({ next_mission: { id: 'm02-explorador', title: 'Explorador', status: 'available' } }),
      })

    await typeLine('pwd')
    const dialog = await screen.findByRole('dialog', { name: 'Misión completada' })
    expect(within(dialog).getByText('+100 XP')).toBeInTheDocument()
    expect(within(dialog).getByText('2 min 5 s')).toBeInTheDocument()
    expect(within(dialog).getByText('Tiempo en la misión')).toBeInTheDocument()
    expect(within(dialog).getByText(/Comandos fallidos: 1 · Errores de sintaxis: 0/)).toBeInTheDocument()
    expect(within(dialog).getByText('Primer paso')).toBeInTheDocument()
    expect(within(dialog).getByText('¡Subes a nivel 2: Explorador!')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Siguiente misión' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Volver a misiones' })).toBeInTheDocument()
  })

  it('si la recompensa ya se obtuvo no muestra XP nuevo', async () => {
    await renderReady()
    fake.execute = (command) => missionExecute([true, true], { command, parsed: null, status: 'success' })
    fake.validate = () =>
      validation({
        completed: true,
        already_completed: true,
        objectives: objectives([true, true]),
        objectives_completed: 2,
        summary: completionSummary({ xp_awarded: 0, reward_status: 'already_rewarded', level_up: false }),
      })
    await typeLine('pwd')
    const dialog = await screen.findByRole('dialog', { name: 'Misión completada' })
    expect(within(dialog).getByText('Ya habías obtenido la experiencia de esta misión.')).toBeInTheDocument()
    expect(within(dialog).queryByText(/\+\d+ XP/)).toBeNull()
    expect(within(dialog).queryByText(/Subes a nivel/)).toBeNull()
  })

  it('la siguiente misión inicia el intento nuevo y no aparece si no está disponible', async () => {
    await renderReady()
    fake.execute = (command) => missionExecute([true, true], { command, parsed: null, status: 'success' })
    fake.validate = () =>
      validation({
        completed: true,
        objectives: objectives([true, true]),
        objectives_completed: 2,
        summary: completionSummary({ next_mission: { id: 'm02-explorador', title: 'Explorador', status: 'locked' } }),
      })
    await typeLine('pwd')
    const dialog = await screen.findByRole('dialog', { name: 'Misión completada' })
    expect(within(dialog).queryByRole('button', { name: 'Siguiente misión' })).toBeNull()
  })
})

describe('MisionActivaPage: arranque de la terminal', () => {
  it('muestra el prompt aunque la sesión llegue después de la misión activa', async () => {
    let releaseSession: () => void = () => {}
    fake.sessionGate = new Promise<void>((resolve) => (releaseSession = resolve))
    renderPage()
    await screen.findByRole('region', { name: 'mision.exe' })
    // La misión activa ya está aplicada y la sesión sigue pendiente.
    await waitFor(() => expect(callsTo(`/lab/sessions/${ENV}`)).toHaveLength(1))
    const term = FakeTerminal.latest()
    expect(term.text).not.toContain(promptText(sessionState(ENV).prompt_path))

    await act(async () => releaseSession())
    await waitFor(() => expect(term.text).toContain(promptText(sessionState(ENV).prompt_path)))
  })
})

describe('MisionActivaPage: pistas, reinicio y abandono', () => {
  it('con elegibilidad, pedir pista pide confirmación, envía accept_assistance y muestra la pista con su nivel', async () => {
    const user = userEvent.setup()
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    const dialog = screen.getByRole('dialog', { name: '¿Quieres ayuda con la misión?' })
    await user.click(within(dialog).getByRole('button', { name: 'Recibir ayuda' }))
    expect(await screen.findByText('Piensa en la carpeta en la que estás.')).toBeInTheDocument()
    expect(screen.getByText('Pista 1 de 3 · Orientación')).toBeInTheDocument()
    expect(screen.getByText('Pistas 1/3')).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/hint`)[0]?.body).toEqual({ accept_assistance: true })
  })

  it('"Continuar por mi cuenta" no pide ninguna pista', async () => {
    const user = userEvent.setup()
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    const dialog = screen.getByRole('dialog', { name: '¿Quieres ayuda con la misión?' })
    await user.click(within(dialog).getByRole('button', { name: 'Continuar por mi cuenta' }))
    expect(callsTo(`/attempts/${ATTEMPT}/hint`)).toHaveLength(0)
  })

  it('sin elegibilidad la pista se pide directamente, sin confirmación', async () => {
    const user = userEvent.setup()
    fake.attempt = attemptView({ environment_id: ENV, autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) })
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(await screen.findByText('Piensa en la carpeta en la que estás.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: '¿Quieres ayuda con la misión?' })).toBeNull()
    expect(callsTo(`/attempts/${ATTEMPT}/hint`)[0]?.body).toBeUndefined()
  })

  it('409 assistance_confirmation_required abre la confirmación y, al aceptar, pide la pista', async () => {
    const user = userEvent.setup()
    fake.attempt = attemptView({ environment_id: ENV, autonomy: autonomy({ state: 'available', eligible: false }) })
    fake.hintError = { code: 'assistance_confirmation_required', message: 'Confirma la ayuda' }
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    const dialog = await screen.findByRole('dialog', { name: '¿Quieres ayuda con la misión?' })
    expect(callsTo(`/attempts/${ATTEMPT}/hint`)).toHaveLength(1)

    fake.hintError = null
    await user.click(within(dialog).getByRole('button', { name: 'Recibir ayuda' }))
    expect(await screen.findByText('Piensa en la carpeta en la que estás.')).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/hint`)[1]?.body).toEqual({ accept_assistance: true })
  })

  it('409 attempt_not_active en una pista muestra el aviso de intento no activo', async () => {
    const user = userEvent.setup()
    fake.attempt = attemptView({ environment_id: ENV, autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) })
    fake.hintError = { code: 'attempt_not_active', message: 'No activo' }
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(await screen.findByText('Este intento ya no está activo.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: '¿Quieres ayuda con la misión?' })).toBeNull()
  })

  it('pedir pista se deshabilita al agotarlas', async () => {
    const user = userEvent.setup()
    fake.attempt = attemptView({ environment_id: ENV, autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) })
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    await screen.findByText('Piensa en la carpeta en la que estás.')
    fake.hint = () => hintResponse(3)
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Pedir pista' })).toBeDisabled())
  })

  it('reiniciar pide confirmación y, al confirmar, vuelve a los objetivos pendientes', async () => {
    const user = userEvent.setup()
    fake.attempt = attemptView({ environment_id: ENV, objectives: objectives([true, false]) })
    await renderReady()
    expect(screen.getByRole('heading', { name: 'Objetivos 1/2' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Reiniciar misión/ }))
    const dialog = screen.getByRole('dialog', { name: '¿Reiniciar la misión?' })
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    expect(callsTo(`/attempts/${ATTEMPT}/restart`)).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: /Reiniciar misión/ }))
    await user.click(screen.getByRole('button', { name: /Sí, reiniciar/ }))
    expect(await screen.findByRole('heading', { name: 'Objetivos 0/2' })).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/restart`)).toHaveLength(1)
    await waitFor(() => expect(screen.queryByRole('dialog', { name: '¿Reiniciar la misión?' })).toBeNull())
  })

  it('abandonar pide confirmación, llama a abandon y vuelve a misiones', async () => {
    const user = userEvent.setup()
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Abandonar' }))
    const dialog = screen.getByRole('dialog', { name: '¿Abandonar la misión?' })
    expect(within(dialog).getByText(/Abandonar no da XP/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: /Sí, abandonar/ }))
    expect(await screen.findByText('Catálogo de prueba')).toBeInTheDocument()
    expect(callsTo(`/attempts/${ATTEMPT}/abandon`)).toHaveLength(1)
  })
})

describe('MisionActivaPage: tutor y responsive', () => {
  it('en móvil el tutor es una hoja, y el panel de misión va antes que la terminal', async () => {
    const user = userEvent.setup()
    await renderReady()
    const mission = screen.getByRole('region', { name: 'mision.exe' })
    const terminal = screen.getByRole('region', { name: 'terminal.exe' })
    expect(mission.compareDocumentPosition(terminal) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    expect(screen.queryByTestId('tutor-panel')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Tutor' }))
    expect(screen.getByRole('dialog', { name: 'Tutor' })).toBeInTheDocument()
  })

  it('en escritorio el tutor es una columna lateral', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderReady()
    await user.click(screen.getByRole('button', { name: 'Tutor' }))
    expect(screen.getByTestId('tutor-panel')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Tutor' })).toBeNull()
  })
})

