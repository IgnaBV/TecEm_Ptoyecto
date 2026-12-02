import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { renderTutorText, splitTutorText } from './tutorText.ts'

describe('splitTutorText', () => {
  it('separa el texto plano y los fragmentos entre comillas invertidas', () => {
    expect(splitTutorText('Usa `mkdir x` ahora')).toEqual([
      { type: 'text', value: 'Usa ' },
      { type: 'code', value: 'mkdir x' },
      { type: 'text', value: ' ahora' },
    ])
  })

  it('una comilla invertida sin pareja se deja como texto', () => {
    expect(splitTutorText('cuidado con `ls')).toEqual([{ type: 'text', value: 'cuidado con `ls' }])
  })

  it('elimina ESC y caracteres de control', () => {
    // oxlint-disable-next-line no-control-regex
    const segments = splitTutorText('hola\u001b[31m \u0007`ls`')
    expect(segments.map((segment) => segment.value).join('')).toBe('hola ls')
  })
})

describe('renderTutorText', () => {
  it('pinta el código como <code> y escapa el HTML (nunca dangerouslySetInnerHTML)', () => {
    const { container } = render(<p>{renderTutorText('<img src=x onerror="alert(1)"> usa `cd ..`')}</p>)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('code')?.textContent).toBe('cd ..')
    expect(container.textContent).toContain('<img src=x onerror="alert(1)"> usa ')
  })
})
