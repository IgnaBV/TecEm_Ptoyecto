import { afterEach, describe, expect, it } from 'vitest'
import { LAST_COPIED_MAX_LENGTH, clearLastCopied, getLastCopied, setLastCopied } from './copyBuffer.ts'

describe('copyBuffer', () => {
  afterEach(() => clearLastCopied())

  it('guarda el último comando y lo devuelve', () => {
    setLastCopied('mkdir proyectos')
    expect(getLastCopied()).toBe('mkdir proyectos')
    setLastCopied('ls')
    expect(getLastCopied()).toBe('ls')
  })

  it('sanea a una sola línea y sin controles', () => {
    setLastCopied('  echo a\nb\tc\x1b[31m  ')
    expect(getLastCopied()).toBe('echo a b c')
  })

  it('limita a 500 caracteres sin partir un carácter', () => {
    setLastCopied('é'.repeat(LAST_COPIED_MAX_LENGTH + 20))
    expect(Array.from(getLastCopied())).toHaveLength(LAST_COPIED_MAX_LENGTH)
  })

  it('clearLastCopied lo vacía', () => {
    setLastCopied('pwd')
    clearLastCopied()
    expect(getLastCopied()).toBe('')
  })
})
