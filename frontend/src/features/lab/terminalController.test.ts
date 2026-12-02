import { describe, expect, it, vi } from 'vitest'
import { executeResponse } from '../../test/labFixtures.ts'
import type { LabExecuteResponse } from '../../types/lab.ts'
import { LabTerminalController, type TerminalLike } from './terminalController.ts'

class RecordingTerminal implements TerminalLike {
  readonly cols = 80
  writes: string[] = []

  write(data: string): void {
    this.writes.push(data)
  }

  clear(): void {
    this.writes.push('<clear>')
  }

  get text(): string {
    return this.writes.join('')
  }
}

// Cualquier control C0 (incluido CR, LF y ESC), DEL o C1.
// oxlint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u001f\u007f-\u009f]/

function setup(execute: (command: string) => Promise<LabExecuteResponse> = async (command) => executeResponse({ command })) {
  const term = new RecordingTerminal()
  const run = vi.fn(execute)
  const controller = new LabTerminalController(term, { execute: run })
  controller.start('~', false)
  return { term, controller, run }
}

function typeKeys(controller: LabTerminalController, text: string): void {
  for (const char of text) controller.handleData(char)
}

const flush = () => new Promise<void>((resolve) => setTimeout(resolve, 0))

describe('LabTerminalController.insertLine', () => {
  it('coloca el comando en la línea y NUNCA lo ejecuta', async () => {
    const { controller, run, term } = setup()

    expect(controller.insertLine('mkdir proyectos')).toBe('inserted')
    await flush()

    expect(controller.editor.buffer).toBe('mkdir proyectos')
    expect(run).not.toHaveBeenCalled()
    expect(term.text).toContain('mkdir proyectos')
  })

  it('el Enter del usuario sí ejecuta, y solo entonces', async () => {
    const { controller, run } = setup()
    controller.insertLine('ls')
    expect(run).not.toHaveBeenCalled()

    controller.handleData('\r')
    expect(run).toHaveBeenCalledWith('ls')
  })

  it('sanea \\r, \\n y ESC: el texto insertado no puede terminar ni ejecutar nada', async () => {
    const { controller, run } = setup()

    expect(controller.insertLine('ls\r\nrm -r x\n\u001b[2J')).toBe('inserted')
    await flush()

    expect(controller.editor.buffer).not.toMatch(CONTROL_CHARS)
    expect(controller.editor.buffer).not.toContain('\u001b')
    expect(controller.editor.buffer).toMatch(/^ls/)
    expect(run).not.toHaveBeenCalled()
  })

  it('sanea caracteres de control sueltos (BEL, NUL, DEL)', () => {
    const { controller, run } = setup()

    controller.insertLine('pwd\u0007\u0000\u007f')

    expect(controller.editor.buffer).not.toMatch(CONTROL_CHARS)
    expect(controller.editor.buffer).toMatch(/^pwd/)
    expect(run).not.toHaveBeenCalled()
  })

  it('needs_confirmation cuando ya hay texto escrito; con replace reemplaza', () => {
    const { controller, run } = setup()
    typeKeys(controller, 'ls')

    expect(controller.insertLine('pwd')).toBe('needs_confirmation')
    expect(controller.editor.buffer).toBe('ls')

    expect(controller.insertLine('pwd', { replace: true })).toBe('inserted')
    expect(controller.editor.buffer).toBe('pwd')
    expect(run).not.toHaveBeenCalled()
  })

  it('una línea solo con espacios no pide confirmación', () => {
    const { controller } = setup()
    typeKeys(controller, '   ')
    expect(controller.insertLine('pwd')).toBe('inserted')
  })

  it('unavailable mientras hay un comando en curso', async () => {
    let finish: (result: LabExecuteResponse) => void = () => {}
    const { controller, run } = setup(() => new Promise((resolve) => (finish = resolve)))

    typeKeys(controller, 'sleep 1\r')
    expect(controller.isBusy).toBe(true)
    expect(controller.insertLine('ls')).toBe('unavailable')
    expect(run).toHaveBeenCalledTimes(1)

    finish(executeResponse({ command: 'sleep 1' }))
    await flush()
    expect(controller.isBusy).toBe(false)
    expect(controller.insertLine('ls')).toBe('inserted')
  })

  it('unavailable antes de tener prompt, y después de dispose', () => {
    const term = new RecordingTerminal()
    const controller = new LabTerminalController(term, { execute: vi.fn() })
    expect(controller.insertLine('ls')).toBe('unavailable')

    controller.start('~', false)
    expect(controller.insertLine('ls')).toBe('inserted')

    controller.dispose()
    expect(controller.insertLine('pwd', { replace: true })).toBe('unavailable')
  })
})

describe('LabTerminalController.pasteText', () => {
  it('pega en el cursor sin ejecutar nunca', async () => {
    const { controller, run } = setup()
    typeKeys(controller, 'ab')
    controller.handleData('\x1b[D')

    expect(controller.pasteText('XY')).toBe('inserted')
    await flush()

    expect(controller.editor.buffer).toBe('aXYb')
    expect(run).not.toHaveBeenCalled()
  })

  it('un salto de línea se inserta como espacio y no envía la línea', async () => {
    const { controller, run } = setup()
    expect(controller.pasteText('pwd\r\nls\n')).toBe('inserted')
    await flush()

    expect(controller.editor.buffer).toBe('pwd ls ')
    expect(run).not.toHaveBeenCalled()
  })

  it('elimina ESC y controles del texto pegado', () => {
    const { controller } = setup()
    controller.pasteText('ls\x1b[31m -la\x07')
    expect(controller.editor.buffer).toBe('ls -la')
    expect(controller.editor.buffer).not.toMatch(CONTROL_CHARS)
  })

  it('respeta maxLength y devuelve empty cuando la línea ya está llena', () => {
    const { controller } = setup()
    expect(controller.pasteText('x'.repeat(600))).toBe('inserted')
    expect(controller.editor.length).toBe(500)
    expect(controller.pasteText('más')).toBe('empty')
    expect(controller.pasteText('\x1b')).toBe('empty')
  })

  it('no inserta nada mientras hay un comando en curso', () => {
    const { controller } = setup()
    controller.setExternalBusy(true)
    expect(controller.pasteText('ls')).toBe('unavailable')
    expect(controller.editor.buffer).toBe('')
  })

  it('no inserta antes de tener prompt', () => {
    const term = new RecordingTerminal()
    const controller = new LabTerminalController(term, { execute: vi.fn(async () => executeResponse({})) })
    expect(controller.pasteText('ls')).toBe('unavailable')
  })
})
