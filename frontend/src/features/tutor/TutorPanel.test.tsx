import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TutorApi, TutorEntry } from '../../hooks/useTutor.ts'
import { clearLastCopied, getLastCopied } from '../lab/copyBuffer.ts'
import { tutorResponse, tutorSuggestions } from '../../test/tutorFixtures.ts'
import type { TutorResponse, TutorResponseType, TutorStatus } from '../../types/tutor.ts'
import { TutorPanel } from './TutorPanel.tsx'

function fakeTutor(overrides: Partial<TutorApi> = {}): TutorApi {
  return {
    entries: [],
    status: 'idle',
    error: null,
    availability: 'available',
    suggestions: [],
    suggestionsStatus: 'ready',
    lastError: null,
    send: vi.fn(() => true),
    askTopic: vi.fn(() => true),
    acceptAssistance: vi.fn(() => true),
    declineAssistance: vi.fn(),
    requestGuidance: vi.fn(() => true),
    explainError: vi.fn(() => true),
    pickSuggestion: vi.fn(() => true),
    retry: vi.fn(),
    dismissError: vi.fn(),
    clear: vi.fn(),
    ...overrides,
  }
}

function tutorEntry(response: TutorResponse, id = 1): TutorEntry {
  return { id, role: 'tutor', response }
}

interface RenderOptions {
  tutor?: Partial<TutorApi>
  onInsert?: (command: string) => void
  insertNotice?: string | null
  onClose?: () => void
}

function renderPanel({ tutor = {}, onInsert = vi.fn(), insertNotice = null, onClose }: RenderOptions = {}) {
  const api = fakeTutor(tutor)
  render(
    <TutorPanel
      tutor={api}
      headingId="tutor-heading"
      onInsert={onInsert}
      insertNotice={insertNotice}
      onDismissInsertNotice={vi.fn()}
      onClose={onClose}
    />,
  )
  return { api, onInsert }
}

function responseArticle(type: TutorResponseType) {
  return document.querySelector<HTMLElement>(`[data-response-type="${type}"]`)
}

afterEach(() => {
  Reflect.deleteProperty(navigator, 'clipboard')
  clearLastCopied()
})

describe('TutorPanel · cabecera y estado', () => {
  it('muestra el título, una sola línea de bienvenida y el estado disponible', () => {
    renderPanel()
    expect(screen.getByRole('heading', { name: 'Tutor' })).toBeInTheDocument()
    expect(screen.getByText(/Pregúntame cómo hacer algo/)).toBeInTheDocument()
    expect(screen.getByTestId('tutor-availability')).toHaveTextContent('disponible')
  })

  it.each([
    ['no_model', 'sin modelo (solo diagnóstico y ayuda rápida)'],
    ['offline', 'sin conexión'],
  ] as const)('muestra el estado %s', (availability, label) => {
    renderPanel({ tutor: { availability } })
    expect(screen.getByTestId('tutor-availability')).toHaveTextContent(label)
  })

  it('no muestra probabilidades, confianza ni estadísticas falsas', () => {
    const { container } = render(
      <TutorPanel
        tutor={fakeTutor({ entries: [tutorEntry(tutorResponse())] })}
        headingId="tutor-heading"
        onInsert={vi.fn()}
        insertNotice={null}
        onDismissInsertNotice={vi.fn()}
      />,
    )
    expect(container.textContent ?? '').not.toMatch(/%|confianza|probabilidad/i)
  })

  it('el botón Limpiar conversación llama a clear', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({ tutor: { entries: [tutorEntry(tutorResponse())] } })
    await user.click(screen.getByRole('button', { name: /Limpiar conversación/ }))
    expect(api.clear).toHaveBeenCalledTimes(1)
  })

  it('Limpiar conversación está desactivado sin mensajes', () => {
    renderPanel()
    expect(screen.getByRole('button', { name: /Limpiar conversación/ })).toBeDisabled()
  })

  it('en la hoja móvil se puede cerrar', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    renderPanel({ onClose })
    await user.click(screen.getByRole('button', { name: 'Cerrar tutor' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

describe('TutorPanel · entrada', () => {
  it('limita a 300 caracteres y muestra el contador', async () => {
    const user = userEvent.setup()
    renderPanel()
    const input = screen.getByRole('textbox', { name: 'Pregunta al tutor' })
    expect(input).toHaveAttribute('maxlength', '300')
    expect(screen.getByTestId('tutor-counter')).toHaveTextContent('0/300')
    await user.type(input, 'abc')
    expect(screen.getByTestId('tutor-counter')).toHaveTextContent('3/300')
  })

  it('Enter envía la pregunta y vacía el campo si se aceptó', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel()
    const input = screen.getByRole('textbox', { name: 'Pregunta al tutor' })
    await user.type(input, 'hola{Enter}')
    expect(api.send).toHaveBeenCalledWith('hola')
    expect(input).toHaveValue('')
  })

  it('si no se acepta la pregunta, el texto se conserva', async () => {
    const user = userEvent.setup()
    renderPanel({ tutor: { send: vi.fn(() => false) } })
    const input = screen.getByRole('textbox', { name: 'Pregunta al tutor' })
    await user.type(input, 'hola{Enter}')
    expect(input).toHaveValue('hola')
  })

  it('el botón de enviar está desactivado con el campo vacío', () => {
    renderPanel()
    expect(screen.getByRole('button', { name: 'Enviar pregunta' })).toBeDisabled()
  })

  it('muestra "Consultando…" mientras espera y no deja enviar', () => {
    renderPanel({ tutor: { status: 'sending' } })
    expect(screen.getByTestId('tutor-sending')).toHaveTextContent('Consultando…')
    expect(screen.getByRole('button', { name: 'Enviar pregunta' })).toBeDisabled()
  })

  it('muestra las sugerencias iniciales como botones funcionales', async () => {
    const user = userEvent.setup()
    const suggestions = tutorSuggestions().suggestions
    const { api } = renderPanel({ tutor: { suggestions } })
    const list = screen.getByRole('list', { name: 'Sugerencias' })
    await user.click(within(list).getByRole('button', { name: '¿Qué comandos puedo usar?' }))
    expect(api.pickSuggestion).toHaveBeenCalledWith(suggestions[0])
  })
})

describe('TutorPanel · tipos de respuesta', () => {
  it.each([
    ['command_recommendation', 'Recomendación'],
    ['generic_example', 'Explicación general'],
    ['clarification', 'Necesito un dato más'],
    ['error_explanation', 'Explicación del error'],
    ['no_error', 'Sin errores recientes'],
    ['unsupported_command', 'No disponible en el laboratorio'],
    ['quick_help', 'Ayuda rápida'],
  ] as const)('etiqueta %s como "%s"', (type, label) => {
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse({ response_type: type }), 1)] } })
    expect(responseArticle(type)).toHaveTextContent(label)
  })

  it.each([
    ['abstention', 'answered', 'No estoy seguro'],
    ['abstention', 'out_of_scope', 'Fuera del laboratorio'],
    ['abstention', 'model_unavailable', 'Tutor sin modelo'],
  ] as const)('abstención (%s/%s) se etiqueta como "%s"', (type, status: TutorStatus, label) => {
    renderPanel({
      tutor: {
        entries: [tutorEntry(tutorResponse({ response_type: type, status, command: null, can_insert: false }))],
      },
    })
    expect(responseArticle(type)).toHaveTextContent(label)
  })

  it('una recomendación muestra el bloque de comando con Copiar e Insertar en terminal', async () => {
    const user = userEvent.setup()
    const onInsert = vi.fn()
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse())] }, onInsert })

    const block = screen.getByTestId('tutor-command')
    expect(within(block).getByText('mkdir proyectos')).toBeInTheDocument()
    await user.click(within(block).getByRole('button', { name: 'Insertar en terminal' }))
    expect(onInsert).toHaveBeenCalledWith('mkdir proyectos')
  })

  it('un ejemplo genérico se marca como Ejemplo y no tiene botón de insertar', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              response_type: 'generic_example',
              command: null,
              can_insert: false,
              example: 'mkdir proyectos',
            }),
          ),
        ],
      },
    })
    expect(screen.getByTestId('tutor-example')).toHaveTextContent('Ejemplo')
    expect(screen.queryByRole('button', { name: 'Insertar en terminal' })).toBeNull()
  })

  it('un comando sin can_insert no ofrece insertar', () => {
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse({ can_insert: false }))] } })
    expect(screen.getByTestId('tutor-command')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Insertar en terminal' })).toBeNull()
  })

  it('muestra la sintaxis, advertencias, notas y nombres posibles', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              syntax: 'rm ARCHIVO',
              warnings: ['No hay papelera: el borrado es definitivo.'],
              notes: ['Ahora mismo hay un archivo llamado `notas.txt`.'],
              candidates: ['notas.txt'],
              missing_parameters: ['nombre del archivo'],
            }),
          ),
        ],
      },
    })
    expect(screen.getByText('rm ARCHIVO')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Advertencias' })).getByText(/No hay papelera/)).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Notas' })).getByText('notas.txt').tagName).toBe('CODE')
    expect(within(screen.getByRole('list', { name: 'Nombres posibles' })).getByText('notas.txt')).toBeInTheDocument()
    expect(screen.getByText(/nombre del archivo/)).toBeInTheDocument()
  })

  it('una explicación de error muestra el comando real y la salida saneada', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              response_type: 'error_explanation',
              command: null,
              can_insert: false,
              diagnosis: {
                kind: 'directory_not_found',
                execution_id: 'e1',
                raw_input: 'cd proyecto',
                status: 'invalid_operation',
                exit_code: 1,
                stderr: 'cd: no existe\u001b[2J',
              },
            }),
          ),
        ],
      },
    })
    const article = responseArticle('error_explanation')
    expect(article).toHaveTextContent('$ cd proyecto')
    expect(article).toHaveTextContent('cd: no existe')
    expect(article?.innerHTML).not.toContain('\u001b')
  })

  it('el texto del tutor no interpreta HTML', () => {
    renderPanel({
      tutor: { entries: [tutorEntry(tutorResponse({ message: '<b>negrita</b> y `ls`' }))] },
    })
    const article = responseArticle('command_recommendation')
    expect(article?.querySelector('b')).toBeNull()
    expect(article?.textContent).toContain('<b>negrita</b>')
    expect(article?.querySelector('code')?.textContent).toBe('ls')
  })
})

describe('TutorPanel · copiar', () => {
  it('Copiar escribe el comando en el portapapeles y lo confirma', async () => {
    const user = userEvent.setup()
    const writeText = vi.fn(async () => {})
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse())] } })

    await user.click(screen.getByRole('button', { name: 'Copiar comando: mkdir proyectos' }))
    expect(writeText).toHaveBeenCalledWith('mkdir proyectos')
    expect(await screen.findByText('Copiado')).toBeInTheDocument()
    expect(getLastCopied()).toBe('mkdir proyectos')
  })

  it('si el portapapeles falla, guarda el comando y avisa de que se pega con clic derecho', async () => {
    const user = userEvent.setup()
    const writeText = vi.fn(async () => {
      throw new Error('denegado')
    })
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse())] } })

    await user.click(screen.getByRole('button', { name: 'Copiar comando: mkdir proyectos' }))
    expect(await screen.findByText('Copiado: clic derecho en la terminal para pegar')).toBeInTheDocument()
    expect(getLastCopied()).toBe('mkdir proyectos')
  })

  it('sin API de portapapeles también guarda el comando y avisa', async () => {
    const user = userEvent.setup()
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: undefined })
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse())] } })
    await user.click(screen.getByRole('button', { name: 'Copiar comando: mkdir proyectos' }))
    expect(await screen.findByText(/clic derecho en la terminal/)).toBeInTheDocument()
    expect(getLastCopied()).toBe('mkdir proyectos')
  })
})

describe('TutorPanel · errores y avisos', () => {
  it('un error muestra Reintentar, que llama a retry', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({
      tutor: {
        error: {
          message: 'Has hecho muchas consultas seguidas.',
          request: { kind: 'message', message: 'hola' },
        },
      },
    })
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('muchas consultas')
    await user.click(within(alert).getByRole('button', { name: /Reintentar/ }))
    expect(api.retry).toHaveBeenCalledTimes(1)
  })

  it('el error se puede cerrar', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({
      tutor: { error: { message: 'x', request: { kind: 'topic', topic: 'commands' } } },
    })
    await user.click(screen.getByRole('button', { name: 'Cerrar error' }))
    expect(api.dismissError).toHaveBeenCalledTimes(1)
  })

  it('muestra el aviso de inserción cuando la terminal no está lista', () => {
    renderPanel({ insertNotice: 'La terminal no está lista.' })
    expect(screen.getByText('La terminal no está lista.').closest('[role="status"]')).not.toBeNull()
  })
})

describe('TutorPanel · desplazamiento y sugerencias compactas', () => {
  const userEntry = (id: number, text: string): TutorEntry => ({ id, role: 'user', text })

  function panelWith(entries: TutorEntry[], extra: Partial<TutorApi> = {}) {
    return (
      <TutorPanel
        tutor={fakeTutor({ entries, ...extra })}
        headingId="tutor-heading"
        onInsert={vi.fn()}
        insertNotice={null}
        onDismissInsertNotice={vi.fn()}
      />
    )
  }

  /** Geometría simulada: los mensajes (LI) empiezan a 300px del borde superior del contenedor. */
  function stubGeometry() {
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
      const top = this.tagName === 'LI' ? 300 : 0
      return { top, bottom: top, left: 0, right: 0, width: 0, height: 0, x: 0, y: top, toJSON: () => ({}) } as DOMRect
    })
  }

  let scrollTo: ReturnType<typeof vi.fn>

  beforeEach(() => {
    scrollTo = vi.fn()
    Object.defineProperty(Element.prototype, 'scrollTo', { value: scrollTo, configurable: true })
    stubGeometry()
  })

  afterEach(() => {
    Reflect.deleteProperty(Element.prototype, 'scrollTo')
  })

  it('al llegar un mensaje desplaza al INICIO del mensaje más reciente, con scroll suave', () => {
    const { rerender } = render(panelWith([]))
    expect(scrollTo).not.toHaveBeenCalled()

    rerender(panelWith([userEntry(1, 'hola'), tutorEntry(tutorResponse(), 2)]))
    expect(scrollTo).toHaveBeenLastCalledWith({ top: 300, behavior: 'smooth' })
  })

  it('al aparecer "Consultando…" vuelve a desplazar', () => {
    const { rerender } = render(panelWith([userEntry(1, 'hola')]))
    scrollTo.mockClear()

    rerender(panelWith([userEntry(1, 'hola')], { status: 'sending' }))
    expect(screen.getByTestId('tutor-sending')).toHaveTextContent('Consultando…')
    expect(scrollTo).toHaveBeenCalledWith({ top: 300, behavior: 'smooth' })
  })

  it('con movimiento reducido el desplazamiento no es suave', () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query.includes('reduce'), media: query }))
    const { rerender } = render(panelWith([]))
    rerender(panelWith([userEntry(1, 'hola')]))
    expect(scrollTo).toHaveBeenLastCalledWith({ top: 300, behavior: 'auto' })
  })

  it('no roba el foco al desplazar', () => {
    const { rerender } = render(panelWith([]))
    const focusBefore = document.activeElement
    rerender(panelWith([userEntry(1, 'hola')]))
    expect(document.activeElement).toBe(focusBefore)
  })

  it('sin conversación las sugerencias son botones normales y no hay botón de plegar', () => {
    const suggestions = tutorSuggestions().suggestions
    render(panelWith([], { suggestions }))
    expect(screen.getByTestId('tutor-suggestions')).toHaveAttribute('data-compact', 'false')
    expect(screen.queryByRole('button', { name: /^Sugerencias/ })).not.toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Sugerencias' }).querySelectorAll('li')).toHaveLength(3)
  })

  it('con mensajes las sugerencias van plegadas tras un botón "Sugerencias (N)"', async () => {
    const user = userEvent.setup()
    const suggestions = tutorSuggestions().suggestions
    const pickSuggestion = vi.fn(() => true)
    render(panelWith([userEntry(1, 'hola')], { suggestions, pickSuggestion }))

    const toggle = screen.getByRole('button', { name: 'Sugerencias (3)' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(toggle).toHaveAttribute('aria-controls', screen.getByTestId('tutor-suggestions').id)
    expect(screen.queryByRole('button', { name: '¿Qué comandos puedo usar?' })).not.toBeInTheDocument()

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    const list = screen.getByRole('list', { name: 'Sugerencias' })
    expect(list).toHaveAttribute('data-compact', 'true')
    expect(list).toHaveClass('flex-wrap')
    const chip = within(list).getByRole('button', { name: '¿Qué comandos puedo usar?' })
    expect(chip).toHaveClass('text-[11px]')

    await user.click(chip)
    expect(pickSuggestion).toHaveBeenCalledWith(suggestions[0])
  })

  it('"Explicar el último error" sigue visible como chip aunque las sugerencias estén plegadas', async () => {
    const user = userEvent.setup()
    const explain = { id: 'explain', label: 'Explicar el último error', action: 'explain_error' as const, execution_id: 'exec-1' }
    const suggestions = [...tutorSuggestions().suggestions, explain]
    const pickSuggestion = vi.fn(() => true)
    render(panelWith([userEntry(1, 'hola')], { suggestions, pickSuggestion }))

    expect(screen.getByRole('button', { name: 'Sugerencias (4)' })).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('button', { name: '¿Qué comandos puedo usar?' })).not.toBeInTheDocument()
    const chip = screen.getByRole('button', { name: 'Explicar el último error' })

    await user.click(chip)
    expect(pickSuggestion).toHaveBeenCalledWith(explain)
  })

  it('al volver a plegar se ocultan los chips normales y se mantiene el de error', async () => {
    const user = userEvent.setup()
    const explain = { id: 'explain', label: 'Explicar el último error', action: 'explain_error' as const, execution_id: 'exec-1' }
    const suggestions = [...tutorSuggestions().suggestions, explain]
    render(panelWith([userEntry(1, 'hola')], { suggestions }))

    const toggle = screen.getByRole('button', { name: 'Sugerencias (4)' })
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: '¿Qué comandos puedo usar?' })).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Explicar el último error' })).toHaveLength(1)

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('button', { name: '¿Qué comandos puedo usar?' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Explicar el último error' })).toBeInTheDocument()
  })
})

describe('TutorPanel · ayuda sobre la misión', () => {
  const confirmation = (
    id = 1,
    extra: { question?: string; assistance?: 'accepted' | 'declined' } = {},
  ): TutorEntry => ({
    id,
    role: 'tutor',
    response: tutorResponse({
      status: 'clarification_required',
      response_type: 'assistance_confirmation',
      assistance: 'contextual',
      title: '¿Quieres ayuda con la misión?',
      message: 'Si te ayudo, contará como una pista y perderás la bonificación por autonomía (+5 %).',
      command: null,
      can_insert: false,
    }),
    ...extra,
  })

  it('una confirmación muestra los dos botones y su etiqueta discreta', () => {
    renderPanel({ tutor: { entries: [confirmation(1, { question: '¿qué comando necesito?' })] } })
    expect(responseArticle('assistance_confirmation')).toHaveTextContent('Ayuda sobre la misión')
    expect(screen.getByRole('button', { name: 'Recibir ayuda' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Continuar por mi cuenta' })).toBeEnabled()
  })

  it('"Recibir ayuda" llama a acceptAssistance con el id de la confirmación', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({ tutor: { entries: [confirmation(7, { question: 'dame los comandos' })] } })
    await user.click(screen.getByRole('button', { name: 'Recibir ayuda' }))
    expect(api.acceptAssistance).toHaveBeenCalledWith(7)
    expect(api.declineAssistance).not.toHaveBeenCalled()
  })

  it('"Continuar por mi cuenta" llama a declineAssistance y no envía nada', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({ tutor: { entries: [confirmation(3, { question: 'dame los comandos' })] } })
    await user.click(screen.getByRole('button', { name: 'Continuar por mi cuenta' }))
    expect(api.declineAssistance).toHaveBeenCalledWith(3)
    expect(api.send).not.toHaveBeenCalled()
    expect(api.acceptAssistance).not.toHaveBeenCalled()
  })

  it('una confirmación ya resuelta no muestra botones', () => {
    renderPanel({ tutor: { entries: [confirmation(1, { question: 'x', assistance: 'declined' })] } })
    expect(screen.queryByRole('button', { name: 'Recibir ayuda' })).toBeNull()
    expect(screen.getByText('Has elegido intentarlo solo.')).toBeInTheDocument()
  })

  it('los botones de la confirmación se desactivan mientras el tutor responde', () => {
    renderPanel({ tutor: { status: 'sending', entries: [confirmation(1, { question: 'x' })] } })
    expect(screen.getByRole('button', { name: 'Recibir ayuda' })).toBeDisabled()
  })

  it.each([
    ['mission_guidance', 'contextual'],
    ['solution_guidance', 'solution_request'],
  ] as const)('%s se etiqueta como "Ayuda sobre la misión"', (type, assistance) => {
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse({ response_type: type, assistance }))] } })
    expect(responseArticle(type)).toHaveTextContent('Ayuda sobre la misión')
  })

  it('muestra el aviso de bonificación perdida solo cuando autonomy_affected es true', () => {
    const warning = 'Has utilizado asistencia en esta misión: ya no optas a la bonificación por autonomía (+5 %). Tu XP base no cambia.'
    const { unmount } = render(
      <TutorPanel
        tutor={fakeTutor({
          entries: [tutorEntry(tutorResponse({ response_type: 'mission_guidance', assistance: 'contextual', autonomy_affected: true }))],
        })}
        headingId="tutor-heading"
        onInsert={vi.fn()}
        insertNotice={null}
        onDismissInsertNotice={vi.fn()}
      />,
    )
    expect(screen.getByText(warning)).toBeInTheDocument()
    unmount()

    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse({ response_type: 'mission_guidance', assistance: 'contextual' }))] } })
    expect(screen.queryByText(warning)).toBeNull()
  })

  it('una respuesta conceptual de misión no muestra la etiqueta de ayuda ni el aviso', () => {
    renderPanel({ tutor: { entries: [tutorEntry(tutorResponse({ assistance: 'conceptual' }))] } })
    expect(screen.queryByText('Ayuda sobre la misión')).toBeNull()
    expect(screen.queryByText(/Has perdido la bonificación/)).toBeNull()
  })
})


describe('TutorPanel · orientación de misión y ayuda rápida', () => {
  it('mission_guidance muestra el encabezado con el objetivo y el nivel', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              response_type: 'mission_guidance',
              assistance: 'contextual',
              objective_key: 'dir',
              objective_description: 'Crear la carpeta proyectos',
              assistance_level: 2,
              command: null,
              can_insert: false,
              message: 'El comando mkdir permite crear directorios.',
            }),
          ),
        ],
      },
    })
    expect(
      screen.getByText('Objetivo: «Crear la carpeta proyectos» · Nivel 2 de 3 (Comando)'),
    ).toBeInTheDocument()
  })

  it('en el nivel 3 muestra la sintaxis genérica', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              response_type: 'mission_guidance',
              assistance: 'contextual',
              objective_description: 'Crear la carpeta proyectos',
              assistance_level: 3,
              command: null,
              can_insert: false,
              syntax: 'mkdir NOMBRE',
            }),
          ),
        ],
      },
    })
    expect(screen.getByText('Nivel 3 de 3 (Sintaxis)', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('mkdir NOMBRE')).toBeInTheDocument()
  })

  it('un nivel de orientación sin objetivo muestra solo el nivel', () => {
    renderPanel({
      tutor: {
        entries: [
          tutorEntry(
            tutorResponse({
              response_type: 'mission_guidance',
              assistance: 'contextual',
              objective_description: null,
              assistance_level: 1,
              command: null,
              can_insert: false,
            }),
          ),
        ],
      },
    })
    expect(screen.getByText('Nivel 1 de 3 (Orientación)')).toBeInTheDocument()
  })

  it('"Ver cómo avanzar" aparece en un diagnóstico con oferta y llama a requestGuidance', async () => {
    const user = userEvent.setup()
    const { api } = renderPanel({
      tutor: {
        entries: [tutorEntry(tutorResponse({ response_type: 'error_explanation', command: null, can_insert: false, assistance_offer: true }), 4)],
      },
    })
    await user.click(screen.getByRole('button', { name: 'Ver cómo avanzar' }))
    expect(api.requestGuidance).toHaveBeenCalledWith(4)
  })

  it('un diagnóstico sin oferta no muestra "Ver cómo avanzar"', () => {
    renderPanel({
      tutor: { entries: [tutorEntry(tutorResponse({ response_type: 'error_explanation', command: null, can_insert: false }))] },
    })
    expect(screen.queryByRole('button', { name: 'Ver cómo avanzar' })).toBeNull()
  })

  it('"Ver cómo avanzar" desaparece una vez pedida la orientación', () => {
    const entry: TutorEntry = {
      id: 4,
      role: 'tutor',
      response: tutorResponse({ response_type: 'error_explanation', command: null, can_insert: false, assistance_offer: true }),
      guidanceRequested: true,
    }
    renderPanel({ tutor: { entries: [entry] } })
    expect(screen.queryByRole('button', { name: 'Ver cómo avanzar' })).toBeNull()
  })

  it('un 409 attempt_not_active muestra el error sin "Reintentar"', () => {
    renderPanel({
      tutor: {
        error: {
          message: 'Este intento ya no está activo.',
          request: { kind: 'message', message: 'x' },
          retryable: false,
        },
      },
    })
    expect(screen.getByRole('alert')).toHaveTextContent('Este intento ya no está activo.')
    expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull()
  })

  it('un error recuperable sigue ofreciendo "Reintentar"', () => {
    renderPanel({
      tutor: {
        error: { message: 'Fallo de red', request: { kind: 'message', message: 'x' } },
      },
    })
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
