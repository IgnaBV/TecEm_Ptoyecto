import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { API, executeResponse } from '../test/labFixtures.ts'
import { tutorResponse, tutorSuggestions } from '../test/tutorFixtures.ts'
import { ApiError } from './apiClient.ts'
import {
  EXECUTION_NOT_FOUND,
  EXECUTION_NOT_FOUND_MESSAGE,
  RATE_LIMITED_MESSAGE,
  TUTOR_OFFLINE_MESSAGE,
  TUTOR_RATE_LIMITED,
  describeTutorError,
  explainTutorError,
  getTutorSuggestions,
  isExecutionNotFoundError,
  isRateLimitedError,
  isTutorOfflineError,
  isTutorSessionError,
  sendTutorMessage,
} from './tutorService.ts'
import { toTutorResponse, toTutorSuggestions } from '../types/tutor.ts'
import { LAB_TOKEN_HEADER } from './labService.ts'

const CREDS = { sessionId: 'sess-1', token: 'secreto' }
const TUTOR = `${API}/lab/sessions/sess-1/tutor`

function lastCall(fetchMock: ReturnType<typeof mockFetch>) {
  const [url, init] = fetchMock.mock.calls.at(-1) ?? []
  return {
    url: String(url),
    method: init?.method,
    headers: (init?.headers ?? {}) as Record<string, string>,
    body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
  }
}

function errorBody(code: string, message = 'Error de prueba') {
  return { detail: { code, message } }
}

describe('tutorService', () => {
  it('envía {message} a …/tutor/message con el token y normaliza la respuesta', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(tutorResponse()))
    const data = await sendTutorMessage(CREDS, { message: 'crea una carpeta llamada proyectos' })
    expect(data.response_type).toBe('command_recommendation')
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${TUTOR}/message`)
    expect(call.method).toBe('POST')
    expect(call.headers[LAB_TOKEN_HEADER]).toBe('secreto')
    expect(call.body).toEqual({ message: 'crea una carpeta llamada proyectos' })
  })

  it('envía {topic} para la ayuda rápida (sin modelo)', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(tutorResponse({ response_type: 'quick_help', source: 'rules' })))
    const data = await sendTutorMessage(CREDS, { topic: 'commands' })
    expect(data.source).toBe('rules')
    expect(lastCall(fetchMock).body).toEqual({ topic: 'commands' })
  })

  it('explain-error envía execution_id, o null para el último error', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(tutorResponse({ response_type: 'error_explanation' })))
    await explainTutorError(CREDS, 'exec-1')
    expect(lastCall(fetchMock).url).toBe(`${TUTOR}/explain-error`)
    expect(lastCall(fetchMock).body).toEqual({ execution_id: 'exec-1' })
    await explainTutorError(CREDS, null)
    expect(lastCall(fetchMock).body).toEqual({ execution_id: null })
  })

  it('getTutorSuggestions hace GET con el token', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(tutorSuggestions()))
    const data = await getTutorSuggestions(CREDS)
    expect(data.suggestions).toHaveLength(3)
    const call = lastCall(fetchMock)
    expect(call.method).toBe('GET')
    expect(call.headers[LAB_TOKEN_HEADER]).toBe('secreto')
  })

  it('una respuesta que no cumple el contrato se rechaza como error de formato', async () => {
    mockFetch(async () => jsonResponse({ status: 'answered', response_type: 'inventado', message: 'x' }))
    await expect(sendTutorMessage(CREDS, { message: 'hola' })).rejects.toMatchObject({ kind: 'parse' })
  })

  it('429 tutor_rate_limited se reconoce y tiene un mensaje en español', async () => {
    mockFetch(async () => jsonResponse(errorBody(TUTOR_RATE_LIMITED, 'demasiadas'), 429))
    const error = await sendTutorMessage(CREDS, { message: 'hola' }).catch((err: unknown) => err)
    expect(isRateLimitedError(error)).toBe(true)
    expect(describeTutorError(error)).toBe(RATE_LIMITED_MESSAGE)
    expect(isTutorSessionError(error)).toBe(false)
  })

  it('404 execution_not_found no se trata como sesión caducada', async () => {
    mockFetch(async () => jsonResponse(errorBody(EXECUTION_NOT_FOUND, 'no'), 404))
    const error = await explainTutorError(CREDS, 'otra').catch((err: unknown) => err)
    expect(isExecutionNotFoundError(error)).toBe(true)
    expect(isTutorSessionError(error)).toBe(false)
    expect(describeTutorError(error)).toBe(EXECUTION_NOT_FOUND_MESSAGE)
  })

  it('401/403 y 404 de sesión sí indican que la sesión ya no sirve', async () => {
    mockFetch(async () => jsonResponse(errorBody('lab_token_invalid', 'token'), 403))
    const error = await getTutorSuggestions(CREDS).catch((err: unknown) => err)
    expect(isTutorSessionError(error)).toBe(true)
  })

  it('un fallo de red se describe como sin conexión', async () => {
    mockFetch(async () => {
      throw new TypeError('Failed to fetch')
    })
    const error = await sendTutorMessage(CREDS, { message: 'hola' }).catch((err: unknown) => err)
    expect(isTutorOfflineError(error)).toBe(true)
    expect(describeTutorError(error)).toBe(TUTOR_OFFLINE_MESSAGE)
  })

  it('describeTutorError usa el mensaje del backend para otros errores', () => {
    const error = new ApiError('x', { kind: 'http', url: 'u', status: 500, body: errorBody('boom', 'Algo falló') })
    expect(describeTutorError(error)).toBe('Algo falló')
  })
})

describe('normalización del contrato', () => {
  it('descarta campos extra como probabilidades o confianza', () => {
    const normalized = toTutorResponse({ ...tutorResponse(), confidence: 0.9, probability: 0.7 })
    expect(normalized).not.toBeNull()
    expect(Object.keys(normalized ?? {})).not.toContain('confidence')
    expect(Object.keys(normalized ?? {})).not.toContain('probability')
  })

  it('can_insert solo es true con un comando concreto', () => {
    expect(toTutorResponse({ ...tutorResponse(), command: null, can_insert: true })?.can_insert).toBe(false)
    expect(toTutorResponse({ ...tutorResponse(), command: 'ls', can_insert: false })?.can_insert).toBe(false)
    expect(toTutorResponse({ ...tutorResponse(), command: 'ls', can_insert: true })?.can_insert).toBe(true)
  })

  it('rechaza estados o tipos fuera del contrato', () => {
    expect(toTutorResponse({ ...tutorResponse(), status: 'raro' })).toBeNull()
    expect(toTutorResponse({ ...tutorResponse(), response_type: 'raro' })).toBeNull()
    expect(toTutorResponse(null)).toBeNull()
  })

  it('filtra sugerencias mal formadas', () => {
    const data = toTutorSuggestions({
      ...tutorSuggestions(),
      suggestions: [{ id: 'x', label: 'Sin acción', action: 'desconocida' }, ...tutorSuggestions().suggestions],
    })
    expect(data?.suggestions).toHaveLength(3)
  })

  it('execution_not_found es el código esperado', () => {
    expect(EXECUTION_NOT_FOUND).toBe('execution_not_found')
    expect(executeResponse()).toBeDefined()
  })
})

describe('tutorService · orientación de misión y pistas sin intento activo', () => {
  it('explain-error con acceptAssistance envía accept_assistance junto al execution_id', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(tutorResponse({ response_type: 'mission_guidance' })))
    await explainTutorError(CREDS, 'exec-1', undefined, { acceptAssistance: true })
    expect(lastCall(fetchMock).body).toEqual({ execution_id: 'exec-1', accept_assistance: true })
  })

  it('describeTutorError traduce el 409 attempt_not_active', () => {
    const error = new ApiError('conflicto', {
      kind: 'http',
      status: 409,
      url: `${TUTOR}/message`,
      body: { detail: { code: 'attempt_not_active', message: 'Intento no activo' } },
    })
    expect(describeTutorError(error)).toBe('Este intento ya no está activo.')
  })
})
