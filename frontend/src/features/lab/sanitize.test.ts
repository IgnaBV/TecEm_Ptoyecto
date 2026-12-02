import { describe, expect, it } from 'vitest'
import { sanitize, toSingleLine, toTerminalText } from './sanitize.ts'
import { formatPrompt, formatStderr, formatStdout, promptText, renderEditLine } from './terminalFormat.ts'

describe('sanitize', () => {
  it('elimina secuencias ANSI de color y de movimiento del cursor', () => {
    expect(sanitize('\x1b[31mrojo\x1b[0m')).toBe('rojo')
    expect(sanitize('a\x1b[2J\x1b[Hb\x1b[10;20Hc')).toBe('abc')
    expect(sanitize('x\x1b[?25ly')).toBe('xy')
  })

  it('elimina OSC (títulos, hipervínculos) y cadenas DCS', () => {
    expect(sanitize('\x1b]0;titulo\x07texto')).toBe('texto')
    expect(sanitize('\x1b]8;;https://evil.example\x1b\\enlace\x1b]8;;\x1b\\')).toBe('enlace')
    expect(sanitize('a\x1bPq#0;2;0;0;0\x1b\\b')).toBe('ab')
  })

  it('elimina ESC sueltos, ESC + carácter y CSI de 8 bits', () => {
    expect(sanitize('a\x1bcb')).toBe('ab')
    expect(sanitize('a\x1b')).toBe('a')
    expect(sanitize('a\x9b31mb')).toBe('ab')
  })

  it('elimina caracteres de control salvo \\n y \\t', () => {
    expect(sanitize('a\x00b\x07c\x08d\re\x7ff\x85g')).toBe('abcdefg')
    expect(sanitize('linea1\nlinea2\tcol')).toBe('linea1\nlinea2\tcol')
  })

  it('deja el HTML como texto literal', () => {
    const html = '<img src=x onerror=alert(1)><script>alert(1)</script>'
    expect(sanitize(html)).toBe(html)
  })

  it('conserva texto Unicode', () => {
    expect(sanitize('año ñandú 😀 ✓')).toBe('año ñandú 😀 ✓')
  })
})

describe('toTerminalText / toSingleLine', () => {
  it('convierte \\n y \\r\\n en \\r\\n y elimina \\r sueltos', () => {
    expect(toTerminalText('a\nb\r\nc\rd')).toBe('a\r\nb\r\ncd')
  })

  it('toSingleLine convierte saltos y tabuladores en espacios', () => {
    expect(toSingleLine('a\nb\tc\x1b[1md')).toBe('a b cd')
  })
})

describe('terminalFormat', () => {
  it('formatea el prompt con usuario en verde y ruta en acento', () => {
    expect(promptText('~/proyectos')).toBe('estudiante@rootquest:~/proyectos$ ')
    const prompt = formatPrompt('~')
    expect(prompt).toContain('\x1b[38;2;143;196;106mestudiante@rootquest')
    expect(prompt).toContain('\x1b[38;2;204;148;123m~')
    expect(prompt.endsWith('$ ')).toBe(true)
  })

  it('sanea el prompt_path', () => {
    expect(promptText('~\x1b[31m/x')).toBe('estudiante@rootquest:~/x$ ')
  })

  it('stdout en color normal y stderr en rojo suave, ambos saneados', () => {
    expect(formatStdout('a\nb')).toBe('a\r\nb\r\n')
    expect(formatStdout('')).toBe('')
    const stderr = formatStderr('error\x1b[2J')
    expect(stderr).toContain('\x1b[38;2;224;122;110m')
    expect(stderr).toContain('error')
    expect(stderr).not.toContain('\x1b[2J')
    expect(formatStderr('')).toBe('')
  })

  it('renderEditLine repinta prompt y línea y coloca el cursor', () => {
    const prompt = promptText('~') // 24 columnas
    const rendered = renderEditLine('~', 'ls', 1, 0, 80)
    expect(rendered.sequence.startsWith('\r\x1b[J')).toBe(true)
    expect(rendered.sequence).toContain('ls')
    expect(rendered.cursorOffset).toBe(prompt.length + 1)
    expect(rendered.sequence.endsWith(`\r\x1b[${prompt.length + 1}C`)).toBe(true)
  })

  it('renderEditLine sube filas cuando la línea anterior estaba ajustada', () => {
    const rendered = renderEditLine('~', 'x'.repeat(10), 10, 50, 20)
    expect(rendered.sequence.startsWith('\x1b[2A\r\x1b[J')).toBe(true)
    // 24 + 10 = 34 → fila 1, columna 14
    expect(rendered.cursorOffset).toBe(34)
    expect(rendered.sequence.endsWith('\r\x1b[14C')).toBe(true)
  })
})
