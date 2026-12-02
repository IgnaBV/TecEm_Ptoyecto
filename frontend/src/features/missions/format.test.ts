import { describe, expect, it } from 'vitest'
import { formatCount, formatDuration, formatRate } from './format.ts'

describe('format', () => {
  it('formatDuration muestra minutos y segundos y "—" sin dato', () => {
    expect(formatDuration(125)).toBe('2 min 5 s')
    expect(formatDuration(0)).toBe('0 min 0 s')
    expect(formatDuration(59.9)).toBe('0 min 59 s')
    expect(formatDuration(null)).toBe('—')
    expect(formatDuration(Number.NaN)).toBe('—')
  })

  it('formatRate y formatCount nunca inventan un 0 para un null', () => {
    expect(formatRate(0.5)).toBe('50 %')
    expect(formatRate(null)).toBe('—')
    expect(formatCount(0)).toBe('0')
    expect(formatCount(null)).toBe('—')
  })
})
