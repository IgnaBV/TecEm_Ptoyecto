import { describe, expect, it } from 'vitest'
import { DEFAULT_API_BASE_URL, parseApiBaseUrl } from './env.ts'

describe('parseApiBaseUrl', () => {
  it('normaliza la barra final', () => {
    expect(parseApiBaseUrl('http://localhost:8000/api/v1/')).toEqual({
      url: 'http://localhost:8000/api/v1',
      isDefault: false,
    })
  })

  it('usa el valor por defecto si no está definida', () => {
    expect(parseApiBaseUrl(undefined)).toEqual({ url: DEFAULT_API_BASE_URL, isDefault: true })
    expect(parseApiBaseUrl('  ')).toEqual({ url: DEFAULT_API_BASE_URL, isDefault: true })
  })

  it('rechaza valores que no son URL http(s)', () => {
    expect(() => parseApiBaseUrl('localhost:8000')).toThrow()
    expect(() => parseApiBaseUrl('not a url')).toThrow()
    expect(() => parseApiBaseUrl('ftp://example.com')).toThrow()
  })
})
