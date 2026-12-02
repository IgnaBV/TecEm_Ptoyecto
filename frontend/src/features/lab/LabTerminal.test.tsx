import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LabExecuteError } from '../../hooks/useLabSession.ts'
import { executeResponse } from '../../test/labFixtures.ts'
import { FakeFitAddon, FakeTerminal } from '../../test/xtermMock.ts'
import type { LabExecuteResponse } from '../../types/lab.ts'
import { clearLastCopied, setLastCopied } from './copyBuffer.ts'
import { LabTerminal, type LabTerminalProps } from './LabTerminal.tsx'
import { WELCOME_MESSAGE } from './terminalController.ts'

type ExecuteMock = ReturnType<typeof vi.fn<(command: string) => Promise<LabExecuteResponse>>>

function renderTerminal(overrides: Partial<LabTerminalProps> = {}) {
  const onExecute: ExecuteMock = vi.fn(async (command: string) => executeResponse({ command }))
  const props: LabTerminalProps = {
    promptPath: '~',
    epoch: 1,
    running: false,
    connection: 'online',
    connectionError: null,
    history: [],
    onExecute,
    ...overrides,
  }
  const view = render(<LabTerminal {...props} />)
  const rerender = (next: Partial<LabTerminalProps>) => view.rerender(<LabTerminal {...props} {...next} />)
  return { ...view, onExecute: (overrides.onExecute as ExecuteMock | undefined) ?? onExecute, term: FakeTerminal.latest(), rerender }
}

async function typeLine(term: FakeTerminal, line: string) {
  await act(async () => {
    for (const char of line) term.type(char)
    term.type('\r')
  })
}

beforeEach(() => {
  FakeTerminal.reset()
  FakeFitAddon.instances = []
})

describe('LabTerminal', () => {
  it('crea xterm con el tema de los tokens, aplica fit y muestra bienvenida y prompt', () => {
    const { term } = renderTerminal()
    expect(term.element).not.toBeNull()
    expect(term.options['theme']).toMatchObject({ background: '#121313', foreground: '#eeeae6', cursor: '#cc947b' })
    expect(String(term.options['fontFamily'])).toContain('JetBrains Mono Variable')
    expect(FakeFitAddon.instances[0]?.fitCount).toBeGreaterThan(0)
    expect(term.addons).toHaveLength(1)
    expect(term.text).toContain(WELCOME_MESSAGE)
    expect(term.text.endsWith('estudiante@rootquest:~$ ')).toBe(true)
    // Usuario en verde y ruta en acento
    expect(term.writes.join('')).toContain('\x1b[38;2;143;196;106mestudiante@rootquest')
  })

  it('envía el comando al pulsar Enter y escribe stdout', async () => {
    const { term, onExecute } = renderTerminal()
    onExecute.mockResolvedValueOnce(executeResponse({ command: 'ls', stdout: 'descargas/\nreadme.txt' }))

    await typeLine(term, 'ls')

    expect(onExecute).toHaveBeenCalledWith('ls')
    expect(term.text).toContain('descargas/\r\nreadme.txt\r\n')
  })

  it('escribe stderr en rojo suave y saneado', async () => {
    const { term, onExecute } = renderTerminal()
    onExecute.mockResolvedValueOnce(
      executeResponse({ status: 'unknown_command', exit_code: 127, stderr: 'foo: orden no encontrada\x1b[2J' }),
    )
    await typeLine(term, 'foo')
    const raw = term.writes.join('')
    expect(raw).toContain('\x1b[38;2;224;122;110mfoo: orden no encontrada')
    expect(raw).not.toContain('\x1b[2J')
  })

  it('actualiza el prompt con el prompt_path de la respuesta', async () => {
    const { term, onExecute } = renderTerminal()
    onExecute.mockResolvedValueOnce(
      executeResponse({ current_directory: '/home/estudiante/proyectos', prompt_path: '~/proyectos' }),
    )
    await typeLine(term, 'cd proyectos')
    expect(term.text.endsWith('estudiante@rootquest:~/proyectos$ ')).toBe(true)
  })

  it('clear_terminal limpia la terminal y vuelve a mostrar el prompt', async () => {
    const { term, onExecute } = renderTerminal()
    const before = term.clearCount
    onExecute.mockResolvedValueOnce(executeResponse({ command: 'clear', clear_terminal: true }))
    await typeLine(term, 'clear')
    expect(term.clearCount).toBe(before + 1)
    expect(term.text.endsWith('estudiante@rootquest:~$ ')).toBe(true)
  })

  it('Ctrl+L ejecuta clear sin perder la línea en edición', async () => {
    const { term, onExecute } = renderTerminal()
    onExecute.mockResolvedValueOnce(executeResponse({ command: 'clear', clear_terminal: true }))
    await act(async () => {
      term.type('l')
      term.type('\x0c')
    })
    expect(onExecute).toHaveBeenCalledWith('clear')
    expect(term.text.endsWith('estudiante@rootquest:~$ l')).toBe(true)
  })

  it('Ctrl+C cancela la línea sin ejecutar', async () => {
    const { term, onExecute } = renderTerminal()
    await act(async () => {
      term.type('r')
      term.type('m')
      term.type('\x03')
    })
    expect(onExecute).not.toHaveBeenCalled()
    expect(term.text).toContain('rm^C\r\n')
  })

  it('una línea vacía no llama al backend', async () => {
    const { term, onExecute } = renderTerminal()
    await typeLine(term, '   ')
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('bloquea la entrada mientras hay una ejecución en curso y muestra el indicador', async () => {
    let release: (() => void) | undefined
    const onExecute: ExecuteMock = vi.fn(
      (command: string) =>
        new Promise<LabExecuteResponse>((resolve) => {
          release = () => resolve(executeResponse({ command, stdout: 'hecho' }))
        }),
    )
    const { term } = renderTerminal({ onExecute })

    await typeLine(term, 'ls')
    expect(screen.getByTestId('lab-running')).toHaveTextContent('Ejecutando…')
    expect(screen.getByTestId('lab-terminal')).toHaveAttribute('aria-busy', 'true')

    await typeLine(term, 'pwd')
    expect(onExecute).toHaveBeenCalledTimes(1)

    await act(async () => release?.())
    await waitFor(() => expect(screen.getByTestId('lab-running')).toHaveTextContent('Listo'))
    expect(term.text).toContain('hecho')
    expect(term.text).not.toContain('pwd')
  })

  it('también bloquea la entrada mientras la página indica running (p. ej. reinicio)', async () => {
    const { term, onExecute } = renderTerminal({ running: true })
    await typeLine(term, 'ls')
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('muestra los errores de red en la terminal', async () => {
    const onExecute: ExecuteMock = vi.fn(async () => {
      throw new LabExecuteError('failed', 'No se pudo conectar con el servidor del laboratorio.')
    })
    const { term } = renderTerminal({ onExecute })
    await typeLine(term, 'ls')
    expect(term.text).toContain('rootquest: No se pudo conectar con el servidor del laboratorio.')
    expect(term.text).toContain('Reintentar conexión')
    expect(term.text.endsWith('estudiante@rootquest:~$ ')).toBe(true)
  })

  it('al cambiar de época (reinicio) limpia la terminal y muestra el prompt nuevo', async () => {
    const { term, rerender, onExecute } = renderTerminal()
    onExecute.mockResolvedValueOnce(executeResponse({ prompt_path: '~/x', current_directory: '/home/estudiante/x' }))
    await typeLine(term, 'cd x')
    const clears = term.clearCount

    rerender({ epoch: 2, promptPath: '~' })

    expect(term.clearCount).toBe(clears + 1)
    const afterClear = term.writes.slice(term.writes.lastIndexOf('<clear>')).join('')
    expect(afterClear).toContain('estudiante@rootquest')
    expect(afterClear).not.toContain(WELCOME_MESSAGE)
  })

  it('muestra el estado de conexión mientras todavía no hay sesión', () => {
    const { term } = renderTerminal({ promptPath: null, epoch: 0, connection: 'offline', connectionError: 'Sin red' })
    expect(term.text).toContain('No se pudo conectar con el laboratorio: Sin red')
    expect(screen.getByTestId('lab-running')).toHaveTextContent('Esperando conexión')
  })

  it('usa el historial previo con ↑', async () => {
    const { term, onExecute } = renderTerminal({ history: ['mkdir proyectos'] })
    await act(async () => {
      term.type('\x1b[A')
      term.type('\r')
    })
    expect(onExecute).toHaveBeenCalledWith('mkdir proyectos')
  })

  it('libera terminal, addon y listeners al desmontar', () => {
    const { term, unmount } = renderTerminal()
    const addon = FakeFitAddon.instances[0]
    expect(term.listenerCount).toBe(1)
    unmount()
    expect(term.disposed).toBe(true)
    expect(addon?.disposed).toBe(true)
    expect(term.listenerCount).toBe(0)
  })

  it('sin puntero táctil no muestra el campo de texto', () => {
    renderTerminal()
    expect(screen.queryByRole('button', { name: /Ejecutar/ })).toBeNull()
  })

  it('en dispositivos táctiles muestra un campo y el botón Ejecutar con el mismo flujo', async () => {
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
    const { term, onExecute } = renderTerminal({ history: ['pwd'] })

    const input = screen.getByRole('textbox', { name: 'Comando' })
    await user.type(input, 'mkdir proyectos')
    expect(term.text).toContain('estudiante@rootquest:~$ mkdir proyectos')
    await user.click(screen.getByRole('button', { name: /Ejecutar/ }))

    expect(onExecute).toHaveBeenCalledWith('mkdir proyectos')
    expect(input).toHaveValue('')

    // ↑ en el campo recupera el historial (local y previo)
    await waitFor(() => expect(screen.getByTestId('lab-running')).toHaveTextContent('Listo'))
    await user.type(input, '{ArrowUp}')
    expect(input).toHaveValue('mkdir proyectos')
    await user.type(input, '{ArrowUp}')
    expect(input).toHaveValue('pwd')
  })
})

describe('LabTerminal · clic derecho pega en el cursor', () => {
  function stubClipboard(readText: () => Promise<string>) {
    const spy = vi.fn(readText)
    Object.defineProperty(navigator, 'clipboard', { value: { readText: spy }, configurable: true })
    return spy
  }

  afterEach(() => {
    Reflect.deleteProperty(navigator, 'clipboard')
    clearLastCopied()
  })

  it('si el portapapeles no se puede leer, pega el último comando copiado sin ejecutarlo', async () => {
    stubClipboard(async () => {
      throw new DOMException('denied', 'NotAllowedError')
    })
    setLastCopied('cat notas.txt')
    const { term, onExecute } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('cat notas.txt'))
    expect(onExecute).not.toHaveBeenCalled()
    expect(term.text).not.toContain('No se pudo leer el portapapeles')
  })

  it('sin API de portapapeles pega el último comando copiado', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    setLastCopied('cat notas.txt')
    const { term, onExecute } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('cat notas.txt'))
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('si el portapapeles tiene texto, tiene prioridad sobre el último comando copiado', async () => {
    stubClipboard(async () => 'echo del sistema')
    setLastCopied('cat notas.txt')
    const { term } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('echo del sistema'))
    expect(term.text).not.toContain('cat notas.txt')
  })

  it('sin portapapeles y sin comando copiado avisa', async () => {
    stubClipboard(async () => '')
    const { term, onExecute } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('No se pudo leer el portapapeles; usa Ctrl+V'))
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('pega el portapapeles en el cursor, sin ejecutar y con el menú contextual anulado', async () => {
    const readText = stubClipboard(async () => 'cat notas.txt')
    const { term, onExecute } = renderTerminal()
    await act(async () => {
      term.type('ab')
      term.type('\x1b[D')
    })

    const notPrevented = fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('acat notas.txtb'))

    expect(notPrevented).toBe(false)
    expect(readText).toHaveBeenCalledTimes(1)
    expect(onExecute).not.toHaveBeenCalled()
    expect(term.focused).toBe(true)
  })

  it('sanea saltos de línea y ESC del portapapeles', async () => {
    stubClipboard(async () => 'echo a\nb\tc\x1b[31m')
    const { term, onExecute } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('echo a b c'))
    expect(term.text).not.toContain('[31m')
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('con la terminal ocupada no lee ni inserta nada', async () => {
    const readText = stubClipboard(async () => 'ls')
    const { term } = renderTerminal({ running: true })
    const prevented = fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await act(async () => {})
    expect(prevented).toBe(false)
    expect(readText).not.toHaveBeenCalled()
    expect(term.writes.join('')).not.toContain('ls')
  })

  it('sin conexión no lee el portapapeles', async () => {
    const readText = stubClipboard(async () => 'ls')
    renderTerminal({ connection: 'offline' })
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await act(async () => {})
    expect(readText).not.toHaveBeenCalled()
  })

  it('si el portapapeles no se puede leer, avisa sin tocar la línea', async () => {
    stubClipboard(async () => {
      throw new DOMException('denied', 'NotAllowedError')
    })
    const { term, onExecute } = renderTerminal()
    await act(async () => {
      term.type('ls')
    })
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('No se pudo leer el portapapeles; usa Ctrl+V'))
    expect(onExecute).not.toHaveBeenCalled()
  })

  it('sin API de portapapeles también avisa', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    const { term } = renderTerminal()
    fireEvent.contextMenu(screen.getByTestId('lab-terminal'))
    await waitFor(() => expect(term.text).toContain('No se pudo leer el portapapeles'))
  })
})
