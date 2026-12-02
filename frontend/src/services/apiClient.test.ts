import { describe, expect, it, vi } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { ApiError, apiClient, apiRequest, buildUrl, csrfStore } from './apiClient.ts'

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

describe('apiClient.post', () => {
  it('envía POST con cuerpo JSON y cabeceras extra', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ ok: true }, 201))

    const data = await apiClient.post<{ ok: boolean }>('/items', { a: 1 }, { headers: { 'X-Test': 'v' } })

    expect(data).toEqual({ ok: true })
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe(`${BASE}/items`)
    expect(init?.method).toBe('POST')
    expect(init?.body).toBe('{"a":1}')
    expect(init?.headers).toMatchObject({ 'Content-Type': 'application/json', 'X-Test': 'v' })
  })

  it('sin cuerpo no envía body ni Content-Type', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiClient.post('/items')
    const init = fetchMock.mock.calls[0]?.[1]
    expect(init?.body).toBeUndefined()
    expect(init?.headers).not.toHaveProperty('Content-Type')
  })
})

describe('apiClient: cookies y CSRF', () => {
  it('envía credentials: include en todas las peticiones (GET y POST)', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiRequest('/health', {}, BASE)
    await apiClient.post('/items', { a: 1 })
    expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe('include')
    expect(fetchMock.mock.calls[1]?.[1]?.credentials).toBe('include')
  })

  it('no añade X-CSRF-Token en GET aunque haya token en memoria', async () => {
    csrfStore.set('csrf-1')
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiClient.get('/auth/me')
    expect(fetchMock.mock.calls[0]?.[1]?.headers).not.toHaveProperty('X-CSRF-Token')
  })

  it('añade X-CSRF-Token en POST, PATCH y DELETE cuando hay token', async () => {
    csrfStore.set('csrf-1')
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiClient.post('/auth/logout')
    await apiClient.patch('/users/me', { display_name: 'Ana' })
    await apiRequest('/lab/me', { method: 'DELETE' }, BASE)
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.headers).toMatchObject({ 'X-CSRF-Token': 'csrf-1' })
    }
  })

  it('sin token en memoria no envía X-CSRF-Token', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({}))
    await apiClient.post('/auth/login', { email: 'a@b.c', password: 'x' })
    expect(fetchMock.mock.calls[0]?.[1]?.headers).not.toHaveProperty('X-CSRF-Token')
  })

  it('csrfStore guarda y olvida el token solo en memoria', () => {
    expect(csrfStore.get()).toBeNull()
    csrfStore.set('csrf-2')
    expect(csrfStore.get()).toBe('csrf-2')
    expect(window.localStorage.length).toBe(0)
    csrfStore.clear()
    expect(csrfStore.get()).toBeNull()
  })
})

describe('apiClient.patch', () => {
  it('envía PATCH con cuerpo JSON', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ display_name: 'Ana' }))
    const data = await apiClient.patch<{ display_name: string }>('/users/me', { display_name: 'Ana' })
    expect(data).toEqual({ display_name: 'Ana' })
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe(`${BASE}/users/me`)
    expect(init?.method).toBe('PATCH')
    expect(init?.body).toBe('{"display_name":"Ana"}')
  })
})
