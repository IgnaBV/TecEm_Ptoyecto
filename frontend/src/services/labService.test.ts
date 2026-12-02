import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { API, COMMANDS, executeResponse, filesystem, sessionCreated, sessionState } from '../test/labFixtures.ts'
import { ApiError } from './apiClient.ts'
import {
  LAB_TOKEN_HEADER,
  createSession,
  describeLabError,
  executeCommand,
  getCommands,
  getFilesystem,
  getHistory,
  getSession,
  isInvalidSessionError,
  labErrorCode,
  resetSession,
} from './labService.ts'

const CREDS = { sessionId: 'sess-1', token: 'secreto' }

function lastCall(fetchMock: ReturnType<typeof mockFetch>) {
  const [url, init] = fetchMock.mock.calls.at(-1) ?? []
  return {
    url: String(url),
    method: init?.method,
    headers: (init?.headers ?? {}) as Record<string, string>,
    body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
  }
}

describe('labService', () => {
  it('createSession hace POST /lab/sessions sin token', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(sessionCreated(), 201))
    const data = await createSession()
    expect(data.token).toBe('tok-1')
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${API}/lab/sessions`)
    expect(call.method).toBe('POST')
    expect(call.headers[LAB_TOKEN_HEADER]).toBeUndefined()
  })

  it('getSession envía X-Lab-Token y codifica el id', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(sessionState()))
    await getSession({ sessionId: 'a/b', token: 't' })
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${API}/lab/sessions/a%2Fb`)
    expect(call.method).toBe('GET')
    expect(call.headers['X-Lab-Token']).toBe('t')
  })

  it('executeCommand hace POST con {command} y el token', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(executeResponse({ command: 'mkdir proyectos' })))
    const result = await executeCommand(CREDS, 'mkdir proyectos')
    expect(result.command).toBe('mkdir proyectos')
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${API}/lab/sessions/sess-1/execute`)
    expect(call.method).toBe('POST')
    expect(call.headers['X-Lab-Token']).toBe('secreto')
    expect(call.headers['Content-Type']).toBe('application/json')
    expect(call.body).toEqual({ command: 'mkdir proyectos' })
  })

  it('getFilesystem, getHistory y resetSession usan sus rutas y el token', async () => {
    const fetchMock = mockFetch(async (input) => {
      const url = String(input)
      if (url.includes('/filesystem')) return jsonResponse(filesystem())
      if (url.includes('/history')) return jsonResponse({ total: 0, limit: 10, offset: 5, items: [] })
      return jsonResponse(sessionState())
    })

    const fs = await getFilesystem(CREDS)
    expect(fs.root.path).toBe('/')
    expect(lastCall(fetchMock)).toMatchObject({
      url: `${API}/lab/sessions/sess-1/filesystem`,
      method: 'GET',
      headers: { 'X-Lab-Token': 'secreto' },
    })

    await getHistory(CREDS, { limit: 10, offset: 5 })
    expect(lastCall(fetchMock).url).toBe(`${API}/lab/sessions/sess-1/history?limit=10&offset=5`)
    expect(lastCall(fetchMock).headers['X-Lab-Token']).toBe('secreto')

    await resetSession(CREDS)
    expect(lastCall(fetchMock)).toMatchObject({
      url: `${API}/lab/sessions/sess-1/reset`,
      method: 'POST',
      headers: { 'X-Lab-Token': 'secreto' },
      body: { confirm: true },
    })
  })

  it('getCommands no necesita sesión y normaliza los campos opcionales', async () => {
    const fetchMock = mockFetch(async () =>
      jsonResponse({ commands: [...COMMANDS, { name: 'pwd', summary: 'Ruta actual', usage: 'pwd' }] }),
    )
    const { commands } = await getCommands()
    expect(lastCall(fetchMock).url).toBe(`${API}/lab/commands`)
    expect(lastCall(fetchMock).headers['X-Lab-Token']).toBeUndefined()
    expect(commands.at(-1)).toEqual({
      name: 'pwd',
      summary: 'Ruta actual',
      usage: 'pwd',
      examples: [],
      notes: [],
      related_intent: null,
    })
  })

  it.each([
    [401, 'lab_token_missing'],
    [403, 'lab_token_invalid'],
    [404, 'lab_session_not_found'],
  ])('convierte un %i en ApiError con el código del contrato', async (status, code) => {
    mockFetch(async () => jsonResponse({ detail: { code, message: 'mensaje en español' } }, status))
    const error = await getSession(CREDS).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(status)
    expect(isInvalidSessionError(error)).toBe(true)
    expect(labErrorCode(error)).toBe(code)
    expect(describeLabError(error)).toBe('mensaje en español')
  })

  it('un 503 o un error de red no se consideran sesión inválida', async () => {
    mockFetch(async () => jsonResponse({ detail: { code: 'lab_capacity_reached', message: 'Lleno' } }, 503))
    const capacity = await createSession().catch((e: unknown) => e)
    expect(isInvalidSessionError(capacity)).toBe(false)
    expect(labErrorCode(capacity)).toBe('lab_capacity_reached')

    mockFetch(async () => {
      throw new TypeError('Failed to fetch')
    })
    const network = await executeCommand(CREDS, 'ls').catch((e: unknown) => e)
    expect((network as ApiError).kind).toBe('network')
    expect(isInvalidSessionError(network)).toBe(false)
    expect(describeLabError(network)).toBe('No se pudo conectar con el servidor del laboratorio.')
  })

  it('rechaza respuestas que no cumplen el contrato', async () => {
    mockFetch(async () => jsonResponse({ hola: 'mundo' }))
    const error = await executeCommand(CREDS, 'ls').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).kind).toBe('parse')
  })
})
