import { describe, expect, it } from 'vitest'
import { LineEditor, tokenizeInput } from './lineEditor.ts'

const KEY = {
  enter: '\r',
  backspace: '\x7f',
  delete: '\x1b[3~',
  left: '\x1b[D',
  right: '\x1b[C',
  up: '\x1b[A',
  down: '\x1b[B',
  home: '\x1b[H',
  end: '\x1b[F',
  ctrlC: '\x03',
  ctrlL: '\x0c',
} as const

/** Teclea carácter a carácter, como hace xterm. */
function typeChars(editor: LineEditor, text: string) {
  for (const char of text) editor.feed(char)
}

describe('tokenizeInput', () => {
  it('separa secuencias de escape, \\r\\n y caracteres', () => {
    expect(tokenizeInput('a\x1b[Db\r\nc')).toEqual(['a', '\x1b[D', 'b', '\r\n', 'c'])
    expect(tokenizeInput('\x1bOA')).toEqual(['\x1bOA'])
    expect(tokenizeInput('😀x')).toEqual(['😀', 'x'])
  })
})

describe('LineEditor', () => {
  it('inserta caracteres y mueve el cursor', () => {
    const editor = new LineEditor()
    expect(editor.feed('l')).toEqual([{ type: 'redraw' }])
    editor.feed('s')
    expect(editor.buffer).toBe('ls')
    expect(editor.cursor).toBe(2)
  })

  it('inserta en mitad de la línea tras mover el cursor con ←', () => {
    const editor = new LineEditor()
    typeChars(editor, 'ct')
    editor.feed(KEY.left)
    editor.feed('a')
    expect(editor.buffer).toBe('cat')
    expect(editor.cursor).toBe(2)
  })

  it('Backspace borra antes del cursor y no hace nada al inicio', () => {
    const editor = new LineEditor()
    typeChars(editor, 'lss')
    editor.feed(KEY.backspace)
    expect(editor.buffer).toBe('ls')
    editor.feed(KEY.home)
    expect(editor.feed(KEY.backspace)).toEqual([])
    expect(editor.buffer).toBe('ls')
    // \b también funciona como retroceso
    editor.feed(KEY.end)
    editor.feed('\b')
    expect(editor.buffer).toBe('l')
  })

  it('Supr borra bajo el cursor y no hace nada al final', () => {
    const editor = new LineEditor()
    typeChars(editor, 'xls')
    editor.feed(KEY.home)
    editor.feed(KEY.delete)
    expect(editor.buffer).toBe('ls')
    expect(editor.cursor).toBe(0)
    editor.feed(KEY.end)
    expect(editor.feed(KEY.delete)).toEqual([])
  })

  it('←/→ respetan los límites e Inicio/Fin (y Ctrl+A/Ctrl+E) saltan a los extremos', () => {
    const editor = new LineEditor()
    typeChars(editor, 'pwd')
    expect(editor.feed(KEY.right)).toEqual([])
    editor.feed(KEY.home)
    expect(editor.cursor).toBe(0)
    expect(editor.feed(KEY.left)).toEqual([])
    editor.feed(KEY.right)
    expect(editor.cursor).toBe(1)
    editor.feed(KEY.end)
    expect(editor.cursor).toBe(3)
    editor.feed('\x01')
    expect(editor.cursor).toBe(0)
    editor.feed('\x05')
    expect(editor.cursor).toBe(3)
    // Variantes de Inicio/Fin y flechas en modo aplicación
    editor.feed('\x1b[1~')
    expect(editor.cursor).toBe(0)
    editor.feed('\x1bOF')
    expect(editor.cursor).toBe(3)
    editor.feed('\x1bOD')
    expect(editor.cursor).toBe(2)
  })

  it('Enter envía la línea, la vacía y la guarda en el historial', () => {
    const editor = new LineEditor()
    typeChars(editor, 'mkdir proyectos')
    expect(editor.feed(KEY.enter)).toEqual([{ type: 'submit', line: 'mkdir proyectos' }])
    expect(editor.buffer).toBe('')
    expect(editor.cursor).toBe(0)
    expect(editor.history).toEqual(['mkdir proyectos'])
  })

  it('no guarda líneas vacías ni duplicados consecutivos en el historial', () => {
    const editor = new LineEditor()
    editor.feed(KEY.enter)
    typeChars(editor, 'ls')
    editor.feed(KEY.enter)
    typeChars(editor, 'ls')
    editor.feed(KEY.enter)
    expect(editor.history).toEqual(['ls'])
  })

  it('↑/↓ recorren el historial y recuperan el borrador', () => {
    const editor = new LineEditor({ history: ['pwd', 'ls'] })
    typeChars(editor, 'ca')
    editor.feed(KEY.up)
    expect(editor.buffer).toBe('ls')
    expect(editor.cursor).toBe(2)
    editor.feed(KEY.up)
    expect(editor.buffer).toBe('pwd')
    expect(editor.feed(KEY.up)).toEqual([])
    expect(editor.buffer).toBe('pwd')
    editor.feed(KEY.down)
    expect(editor.buffer).toBe('ls')
    editor.feed(KEY.down)
    expect(editor.buffer).toBe('ca')
    expect(editor.feed(KEY.down)).toEqual([])
  })

  it('↑ sin historial no hace nada', () => {
    const editor = new LineEditor()
    expect(editor.feed(KEY.up)).toEqual([])
    expect(editor.feed(KEY.down)).toEqual([])
  })

  it('seedHistory añade entradas antiguas antes de las locales', () => {
    const editor = new LineEditor()
    typeChars(editor, 'ls')
    editor.feed(KEY.enter)
    editor.seedHistory(['pwd', ''])
    expect(editor.history).toEqual(['pwd', 'ls'])
  })

  it('Ctrl+C cancela la línea sin enviarla', () => {
    const editor = new LineEditor()
    typeChars(editor, 'rm notas.txt')
    expect(editor.feed(KEY.ctrlC)).toEqual([{ type: 'cancel', line: 'rm notas.txt' }])
    expect(editor.buffer).toBe('')
    expect(editor.history).toEqual([])
  })

  it('Ctrl+L pide limpiar la pantalla conservando la línea', () => {
    const editor = new LineEditor()
    typeChars(editor, 'ls')
    expect(editor.feed(KEY.ctrlL)).toEqual([{ type: 'clear' }])
    expect(editor.buffer).toBe('ls')
  })

  it('pegar texto con saltos de línea lo inserta como espacios y nunca ejecuta', () => {
    const editor = new LineEditor()
    const actions = editor.feed('mkdir a\r\nmkdir b\nls\r')
    expect(actions).toEqual([{ type: 'redraw' }])
    expect(editor.buffer).toBe('mkdir a mkdir b ls ')
    expect(editor.history).toEqual([])
  })

  it('al pegar se descartan secuencias ESC y caracteres de control', () => {
    const editor = new LineEditor()
    editor.feed('\x1b[200~cat\x07 \x1b[31mreadme.txt\x1b[0m\x1b[201~')
    expect(editor.buffer).toBe('cat readme.txt')
  })

  it('pegar un solo salto de línea no ejecuta', () => {
    const editor = new LineEditor()
    expect(editor.feed('\r\n')).toEqual([{ type: 'redraw' }])
    expect(editor.buffer).toBe(' ')
  })

  it('ignora otros caracteres de control y secuencias ESC desconocidas', () => {
    const editor = new LineEditor()
    typeChars(editor, 'ls')
    for (const data of ['\t', '\x04', '\x00', '\x1b', '\x1b[1;5D', '\x1b[15~', '\x1bOP', '\x9b']) {
      expect(editor.feed(data)).toEqual([])
    }
    expect(editor.buffer).toBe('ls')
    expect(editor.cursor).toBe(2)
  })

  it('respeta la longitud máxima', () => {
    const editor = new LineEditor({ maxLength: 5 })
    editor.feed('abcdefgh')
    expect(editor.buffer).toBe('abcde')
    expect(editor.feed('z')).toEqual([])
  })

  it('replace sustituye la línea (campo táctil) y deja el cursor al final', () => {
    const editor = new LineEditor()
    editor.replace('cd\ndocumentos')
    expect(editor.buffer).toBe('cd documentos')
    expect(editor.cursor).toBe(13)
    expect(editor.submit()).toBe('cd documentos')
    expect(editor.history).toEqual(['cd documentos'])
  })

  it('trata los emoji como un solo carácter', () => {
    const editor = new LineEditor()
    editor.feed('😀')
    editor.feed('a')
    editor.feed(KEY.left)
    editor.feed(KEY.backspace)
    expect(editor.buffer).toBe('a')
  })
})
