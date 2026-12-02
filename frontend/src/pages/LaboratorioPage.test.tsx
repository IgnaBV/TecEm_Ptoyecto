import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SAFE_ENVIRONMENT_NOTICE } from '../features/lab/LabInfoPanel.tsx'
import { LAB_STORAGE_KEY } from '../hooks/useLabSession.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { defaultTutorReply, mockLabBackend, type FakeLabBackend } from '../test/labFixtures.ts'
import { tutorResponse } from '../test/tutorFixtures.ts'
import { FakeTerminal } from '../test/xtermMock.ts'
import { RATE_LIMITED_MESSAGE } from '../services/tutorService.ts'
import { LaboratorioPage, XL_SCREEN_QUERY } from './LaboratorioPage.tsx'

let backend: FakeLabBackend

async function renderPage() {
  render(<LaboratorioPage />)
  await waitFor(() => expect(screen.getByTestId('lab-connection')).toHaveTextContent('En línea'))
  await screen.findByRole('treeitem', { name: 'readme.txt' })
}

async function typeLine(line: string) {
  const term = FakeTerminal.latest()
  await act(async () => {
    for (const char of line) term.type(char)
    term.type('\r')
  })
}

const resetCalls = () => backend.calls.filter((call) => call.path.endsWith('/reset'))

beforeEach(() => {
  FakeTerminal.reset()
  backend = mockLabBackend()
})

describe('LaboratorioPage', () => {
  it('muestra encabezado, terminal.exe, explorador, directorio actual, conexión y aviso de seguridad', async () => {
    await renderPage()
    expect(screen.getByRole('heading', { level: 1, name: 'Laboratorio' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'terminal.exe' })).toBeInTheDocument()
    expect(screen.getByRole('tree', { name: /Sistema de archivos/ })).toBeInTheDocument()
    expect(screen.getByTestId('lab-cwd')).toHaveTextContent('/home/estudiante')
    expect(screen.getByText(SAFE_ENVIRONMENT_NOTICE)).toBeInTheDocument()
    expect(FakeTerminal.latest().text).toContain('estudiante@rootquest:~$ ')
  })

  it('el flujo completo actualiza explorador, directorio y prompt', async () => {
    await renderPage()
    await typeLine('mkdir proyectos')
    expect(await screen.findByRole('treeitem', { name: 'proyectos' })).toBeInTheDocument()

    await typeLine('rm notas.txt')
    await waitFor(() => expect(screen.queryByRole('treeitem', { name: 'notas.txt' })).toBeNull())

    await typeLine('cd proyectos')
    await waitFor(() => expect(screen.getByTestId('lab-cwd')).toHaveTextContent('/home/estudiante/proyectos'))
    expect(screen.getByRole('treeitem', { name: 'proyectos' })).toHaveAttribute('aria-current', 'location')
    expect(FakeTerminal.latest().text.endsWith('estudiante@rootquest:~/proyectos$ ')).toBe(true)
  })

  it('reinicio: cancelar no llama a reset', async () => {
    const user = userEvent.setup()
    await renderPage()

    await user.click(screen.getByRole('button', { name: /Reiniciar entorno/ }))
    const dialog = screen.getByRole('dialog', { name: '¿Reiniciar el entorno?' })
    expect(within(dialog).getByRole('button', { name: 'Cancelar' })).toHaveFocus()

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('dialog')).toBeNull()

    // Escape también cancela
    await user.click(screen.getByRole('button', { name: /Reiniciar entorno/ }))
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(resetCalls()).toHaveLength(0)
  })

  it('reinicio: confirmar llama a reset, limpia la terminal y muestra el prompt nuevo', async () => {
    const user = userEvent.setup()
    await renderPage()
    await typeLine('mkdir proyectos')
    await typeLine('cd proyectos')
    await waitFor(() => expect(screen.getByTestId('lab-cwd')).toHaveTextContent('/home/estudiante/proyectos'))
    const term = FakeTerminal.latest()
    const clears = term.clearCount

    await user.click(screen.getByRole('button', { name: /Reiniciar entorno/ }))
    await user.click(screen.getByRole('button', { name: /Sí, reiniciar/ }))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(resetCalls()).toHaveLength(1)
    expect(resetCalls()[0]?.body).toEqual({ confirm: true })
    expect(term.clearCount).toBe(clears + 1)
    expect(term.text.endsWith('estudiante@rootquest:~$ ')).toBe(true)
    await waitFor(() => expect(screen.getByTestId('lab-cwd')).toHaveTextContent(/^\/home\/estudiante$/))
    await waitFor(() => expect(screen.queryByRole('treeitem', { name: 'proyectos' })).toBeNull())
  })

  it('el botón Comandos abre la ayuda con la lista de GET /lab/commands', async () => {
    const user = userEvent.setup()
    await renderPage()

    await user.click(screen.getByRole('button', { name: /Comandos/ }))
    const dialog = screen.getByRole('dialog', { name: 'Comandos disponibles' })
    expect(await within(dialog).findByRole('heading', { name: 'mkdir' })).toBeInTheDocument()
    expect(within(dialog).getByText('Crea directorios')).toBeInTheDocument()
    expect(within(dialog).getByText('mkdir DIRECTORIO...')).toBeInTheDocument()
    expect(within(dialog).getByText('mkdir proyectos')).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Cerrar' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('el botón Archivos despliega el panel del explorador (móvil)', async () => {
    const user = userEvent.setup()
    await renderPage()
    const toggle = screen.getByRole('button', { name: /Archivos/ })
    const panel = screen.getByTestId('lab-files-panel')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(toggle).toHaveAttribute('aria-controls', panel.id)
    expect(panel).toHaveAttribute('data-open', 'false')
    expect(panel).toHaveClass('hidden', 'lg:block')

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(panel).toHaveAttribute('data-open', 'true')
    expect(panel).not.toHaveClass('hidden')
  })

  it('en dispositivos táctiles muestra el campo de comando con el botón Ejecutar', async () => {
    vi.stubGlobal(
      'matchMedia',
      (query: string) =>
        ({
          matches: query === '(pointer: coarse)',
          media: query,
          addEventListener: () => {},
          removeEventListener: () => {},
        }) as unknown as MediaQueryList,
    )
    const user = userEvent.setup()
    await renderPage()

    await user.type(screen.getByRole('textbox', { name: 'Comando' }), 'mkdir proyectos')
    await user.click(screen.getByRole('button', { name: /Ejecutar/ }))

    expect(await screen.findByRole('treeitem', { name: 'proyectos' })).toBeInTheDocument()
    expect(backend.calls.find((call) => call.path.endsWith('/execute'))?.body).toEqual({ command: 'mkdir proyectos' })
  })

  it('avisa cuando la sesión guardada ya no existe y crea un entorno nuevo', async () => {
    window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId: 'vieja', token: 'x' }))
    await renderPage()
    expect(screen.getByText(/Se creó un entorno nuevo/)).toBeInTheDocument()
  })

  it('sin backend muestra "Sin conexión" y permite reintentar', async () => {
    const user = userEvent.setup()
    backend.offline = true
    render(<LaboratorioPage />)
    await waitFor(() => expect(screen.getByTestId('lab-connection')).toHaveTextContent('Sin conexión'))
    expect(screen.getByRole('button', { name: /Reiniciar entorno/ })).toBeDisabled()

    backend.offline = false
    await user.click(screen.getByRole('button', { name: /Reintentar conexión/ }))
    await waitFor(() => expect(screen.getByTestId('lab-connection')).toHaveTextContent('En línea'))
    expect(FakeTerminal.latest().text).toContain('estudiante@rootquest:~$ ')
  })
})

type Viewport = 'xl' | 'lg' | 'mobile'

const VIEWPORT_MATCHES: Record<Viewport, readonly string[]> = {
  xl: ['(min-width: 64rem)', XL_SCREEN_QUERY],
  lg: ['(min-width: 64rem)'],
  mobile: [],
}

/**
 * Simula el viewport. `xl` cumple (min-width: 80rem) (columna del tutor);
 * `lg` (1024px) solo cumple lg, así que el tutor es la hoja; `mobile` no cumple ninguno.
 */
function stubViewport(viewport: Viewport) {
  vi.stubGlobal(
    'matchMedia',
    (query: string) =>
      ({
        matches: VIEWPORT_MATCHES[viewport].includes(query),
        media: query,
        addEventListener: () => {},
        removeEventListener: () => {},
      }) as unknown as MediaQueryList,
  )
}

const executeCalls = () => backend.calls.filter((call) => call.path.endsWith('/execute'))
const tutorCalls = (suffix: string) => backend.calls.filter((call) => call.path.endsWith(suffix))
const tutorButton = () => screen.getByRole('button', { name: 'Tutor' })

async function openTutor(user: ReturnType<typeof userEvent.setup>) {
  await user.click(tutorButton())
}

async function askTutor(user: ReturnType<typeof userEvent.setup>, question: string) {
  await user.type(screen.getByRole('textbox', { name: 'Pregunta al tutor' }), `${question}{Enter}`)
}

describe('LaboratorioPage · tutor', () => {
  it('en escritorio, el botón Tutor abre y cierra una columna lateral sin quitar la terminal', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()

    const toggle = tutorButton()
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByTestId('tutor-panel')).toBeNull()

    await user.click(toggle)
    const panel = screen.getByTestId('tutor-panel')
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(toggle).toHaveAttribute('aria-controls', panel.id)
    expect(screen.getByTestId('lab-layout').className).toContain('xl:grid-cols-[minmax(0,1fr)_24rem]')
    expect(screen.getByTestId('lab-terminal')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Tutor' })).toBeNull()

    await user.click(toggle)
    expect(screen.queryByTestId('tutor-panel')).toBeNull()
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
  })

  it('en pantallas pequeñas, el tutor es un diálogo a pantalla completa que se cierra', async () => {
    stubViewport('lg')
    const user = userEvent.setup()
    await renderPage()

    await openTutor(user)
    const dialog = screen.getByRole('dialog', { name: 'Tutor' })
    expect(screen.queryByTestId('tutor-panel')).toBeNull()
    expect(tutorButton()).toHaveAttribute('aria-expanded', 'true')

    await user.click(within(dialog).getByRole('button', { name: 'Cerrar tutor' }))
    expect(screen.queryByRole('dialog', { name: 'Tutor' })).toBeNull()
    expect(tutorButton()).toHaveAttribute('aria-expanded', 'false')
  })

  it('al abrir pide las sugerencias; un tema envía {topic} y muestra la respuesta', async () => {
    stubViewport('xl')
    backend.onTutor = (suffix, body) =>
      suffix === '/tutor/message' && typeof body === 'object' && body !== null && 'topic' in body
        ? jsonResponse(
            tutorResponse({
              response_type: 'quick_help',
              source: 'rules',
              title: 'Ayuda rápida',
              command: null,
              can_insert: false,
            }),
          )
        : defaultTutorReply(suffix)
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)

    await user.click(await screen.findByRole('button', { name: '¿Qué comandos puedo usar?' }))
    const response = await screen.findByTestId('tutor-response')
    expect(response).toHaveAttribute('data-response-type', 'quick_help')
    expect(tutorCalls('/tutor/suggestions').length).toBeGreaterThan(0)
    expect(tutorCalls('/tutor/message').at(-1)?.body).toEqual({ topic: 'commands' })
  })

  it('una pregunta recomienda un comando; insertarlo lo deja en la terminal sin ejecutarlo', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)

    await askTutor(user, 'crea una carpeta llamada proyectos')
    await user.click(await screen.findByRole('button', { name: 'Insertar en terminal' }))

    expect(tutorCalls('/tutor/message').at(-1)?.body).toEqual({ message: 'crea una carpeta llamada proyectos' })
    expect(FakeTerminal.latest().writes.join('')).toContain('mkdir proyectos')
    expect(FakeTerminal.latest().focused).toBe(true)
    expect(executeCalls()).toHaveLength(0)
    expect(screen.getByTestId('tutor-panel')).toBeInTheDocument()
  })

  it('si la terminal tiene texto escrito, pide confirmación antes de reemplazarlo', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)
    const term = FakeTerminal.latest()
    await act(async () => {
      term.type('l')
      term.type('s')
    })

    await askTutor(user, 'crea una carpeta llamada proyectos')
    await user.click(await screen.findByRole('button', { name: 'Insertar en terminal' }))
    const dialog = screen.getByRole('dialog', { name: '¿Reemplazar la línea actual?' })
    expect(dialog).toHaveTextContent('Ahora: ls')

    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('dialog', { name: '¿Reemplazar la línea actual?' })).toBeNull()
    expect(term.writes.join('')).not.toContain('mkdir proyectos')

    await user.click(screen.getByRole('button', { name: 'Insertar en terminal' }))
    await user.click(screen.getByRole('button', { name: 'Reemplazar' }))
    expect(term.writes.join('')).toContain('mkdir proyectos')
    expect(executeCalls()).toHaveLength(0)
  })

  it('por debajo de xl (incluido lg), insertar cierra la hoja y deja la terminal lista', async () => {
    stubViewport('lg')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)
    const sheet = screen.getByRole('dialog', { name: 'Tutor' })

    await askTutor(user, 'crea una carpeta llamada proyectos')
    await user.click(await within(sheet).findByRole('button', { name: 'Insertar en terminal' }))

    expect(screen.queryByRole('dialog', { name: 'Tutor' })).toBeNull()
    expect(FakeTerminal.latest().writes.join('')).toContain('mkdir proyectos')
    expect(executeCalls()).toHaveLength(0)
  })

  it('reiniciar el entorno borra la conversación del tutor', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)
    await askTutor(user, 'crea una carpeta llamada proyectos')
    await screen.findByTestId('tutor-response')

    await user.click(screen.getByRole('button', { name: /Reiniciar entorno/ }))
    await user.click(screen.getByRole('button', { name: /Sí, reiniciar/ }))

    await waitFor(() => expect(screen.queryByTestId('tutor-response')).toBeNull())
    expect(screen.getByTestId('tutor-panel')).toBeInTheDocument()
  })

  it('un 429 muestra el aviso de límite con Reintentar', async () => {
    stubViewport('xl')
    backend.onTutor = (suffix) =>
      suffix === '/tutor/message'
        ? jsonResponse({ detail: { code: 'tutor_rate_limited', message: 'Demasiadas consultas' } }, 429)
        : defaultTutorReply(suffix)
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)
    await askTutor(user, 'hola')

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(RATE_LIMITED_MESSAGE)
    expect(within(alert).getByRole('button', { name: /Reintentar/ })).toBeInTheDocument()
  })

  it('con el tutor abierto, la terminal sigue funcionando normalmente', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)

    await typeLine('mkdir proyectos')
    expect(await screen.findByRole('treeitem', { name: 'proyectos' })).toBeInTheDocument()
    expect(executeCalls()).toHaveLength(1)
  })

  it('la columna del tutor solo aparece desde xl: a 1024px (lg) el tutor es la hoja', async () => {
    stubViewport('lg')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)
    expect(screen.getByRole('dialog', { name: 'Tutor' })).toBeInTheDocument()
    expect(screen.queryByTestId('tutor-panel')).toBeNull()
    expect(screen.getByTestId('lab-layout').className).not.toContain('24rem')
  })

  it('con el tutor abierto en xl, el explorador sube encima de la terminal y se despliega con Archivos', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()
    await openTutor(user)

    const layout = screen.getByTestId('lab-layout')
    expect(layout.className).toContain('xl:grid-cols-[minmax(0,1fr)_24rem]')
    expect(layout.className).not.toContain('15rem')

    const toggle = screen.getByRole('button', { name: /Archivos/ })
    const panel = screen.getByTestId('lab-files-panel')
    expect(toggle).not.toHaveClass('lg:hidden')
    expect(panel).toHaveClass('hidden')
    expect(toggle).toHaveAttribute('aria-expanded', 'false')

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(panel).toHaveAttribute('data-open', 'true')
    expect(panel).not.toHaveClass('hidden')
    expect(within(panel).getByRole('tree')).toBeInTheDocument()
    // Ocupa toda la fila superior de la cuadrícula (el orden visual lo da order-1 en CSS).
    expect(panel.parentElement).toHaveClass('order-1', 'col-span-full')
  })

  it('con el tutor cerrado, el diseño original se mantiene: explorador en columna y sin botón Archivos visible en escritorio', async () => {
    stubViewport('xl')
    const user = userEvent.setup()
    await renderPage()

    const layout = screen.getByTestId('lab-layout')
    expect(layout.className).toContain('xl:grid-cols-[17rem_minmax(0,1fr)]')
    expect(layout.className).not.toContain('24rem')
    expect(screen.getByRole('button', { name: /Archivos/ })).toHaveClass('lg:hidden')
    const panel = screen.getByTestId('lab-files-panel')
    expect(panel).toHaveClass('hidden', 'lg:block')
    expect(panel).not.toHaveClass('col-span-full')
    expect(screen.queryByTestId('tutor-panel')).toBeNull()

    await user.click(screen.getByRole('button', { name: /Archivos/ }))
    expect(panel).toHaveAttribute('data-open', 'true')
  })
})
