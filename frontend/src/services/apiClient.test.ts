import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { ApiError, apiRequest, buildUrl } from './apiClient.ts'

const BASE = 'http://localhost:8000/api/v1'

describe('buildUrl', () => {
  it('une base y ruta sin duplicar barras', () => {
    expect(buildUrl(`${BASE}/`, '/health')).toBe(`${BASE}/health`)
    expect(buildUrl(BASE, 'health')).toBe(`${BASE}/health`)
  })
})

describe('apiRequest', () => {
  it('devuelve el JSON parseado en una respuesta 2xx', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ hello: 'world' }))

    const data = await apiRequest<{ hello: string }>('/health', {}, BASE)

    expect(data).toEqual({ hello: 'world' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe(`${BASE}/health`)
    expect(init?.method).toBe('GET')
    expect(init?.signal).toBeInstanceOf(AbortSignal)
  })

  it('usa VITE_API_BASE_URL como base por defecto', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiRequest('/health')
    expect(fetchMock.mock.calls[0]?.[0]).toBe(`${BASE}/health`)
  })

  it('lanza ApiError de tipo http con estado y cuerpo ante un error HTTP', async () => {
    mockFetch(async () => jsonResponse({ detail: 'boom' }, 500))

    const error = await apiRequest('/health', {}, BASE).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    const apiError = error as ApiError
    expect(apiError.kind).toBe('http')
    expect(apiError.status).toBe(500)
    expect(apiError.body).toEqual({ detail: 'boom' })
  })

  it('lanza ApiError de tipo network cuando la red falla', async () => {
    mockFetch(async () => {
      throw new TypeError('Failed to fetch')
    })

    const error = await apiRequest('/health', {}, BASE).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).kind).toBe('network')
    expect((error as ApiError).status).toBeNull()
  })

  it('lanza ApiError de tipo timeout si el servidor no responde a tiempo', async () => {
    vi.useFakeTimers()
    mockFetch(
      (_input, init) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        }),
    )

    const promise = apiRequest('/health', { timeoutMs: 100 }, BASE).catch((e: unknown) => e)
    await vi.advanceTimersByTimeAsync(150)
    const error = await promise

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).kind).toBe('timeout')
  })
})
