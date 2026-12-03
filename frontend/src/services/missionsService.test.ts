import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { API } from '../test/labFixtures.ts'
import {
  attemptView,
  catalog,
  completionSummary,
  hintResponse,
  missionDetail,
  missionExecute,
  validation,
} from '../test/missionFixtures.ts'
import { ApiError } from './apiClient.ts'
import {
  abandonAttempt,
  activeAttemptConflict,
  executeMissionCommand,
  getActiveAttempt,
  getCatalog,
  getMission,
  isAssistanceConfirmationRequiredError,
  isAttemptNotActiveError,
  isMissionLockedError,
  isMissionRateLimitedError,
  requestHint,
  restartAttempt,
  startMission,
  validateAttempt,
} from './missionsService.ts'
import { CSRF_TOKEN } from '../test/authFixtures.ts'
import { csrfStore } from './apiClient.ts'

function lastCall(fetchMock: ReturnType<typeof mockFetch>) {
  const [url, init] = fetchMock.mock.calls.at(-1) ?? []
  return {
    url: String(url),
    method: init?.method ?? 'GET',
    headers: (init?.headers ?? {}) as Record<string, string>,
    body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
  }
}

function errorResponse(status: number, detail: Record<string, unknown>) {
  return jsonResponse({ detail }, status)
}

async function capture<T>(promise: Promise<T>): Promise<unknown> {
  try {
    await promise
    return null
  } catch (error) {
    return error
  }
}

describe('missionsService: lecturas', () => {
  it('getCatalog llama a GET /missions y valida el catálogo', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(catalog()))
    const data = await getCatalog()
    expect(lastCall(fetchMock).url).toBe(`${API}/missions`)
    expect(lastCall(fetchMock).method).toBe('GET')
    expect(data.chapters[0]?.missions).toHaveLength(2)
  })

  it('getCatalog rechaza una respuesta que no cumple el contrato', async () => {
    mockFetch(async () => jsonResponse({ nope: true }))
    const error = await capture(getCatalog())
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).kind).toBe('parse')
  })

  it('getMission codifica el id en la ruta', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(missionDetail()))
    const data = await getMission('m01-primera-terminal')
    expect(lastCall(fetchMock).url).toBe(`${API}/missions/m01-primera-terminal`)
    expect(data.hints_total).toBe(3)
  })

  it('getActiveAttempt devuelve el intento o null', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ attempt: attemptView() }))
    const attempt = await getActiveAttempt()
    expect(lastCall(fetchMock).url).toBe(`${API}/missions/active`)
    expect(attempt?.attempt_id).toBe('att-1')

    mockFetch(async () => jsonResponse({ attempt: null }))
    expect(await getActiveAttempt()).toBeNull()
  })
})

describe('missionsService: escrituras con CSRF', () => {
  it('startMission envía POST con X-CSRF-Token cuando hay sesión', async () => {
    csrfStore.set(CSRF_TOKEN)
    const fetchMock = mockFetch(async () => jsonResponse(attemptView(), 201))
    await startMission('m01-primera-terminal')
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${API}/missions/m01-primera-terminal/start`)
    expect(call.method).toBe('POST')
    expect(call.headers['X-CSRF-Token']).toBe(CSRF_TOKEN)
  })

  it('executeMissionCommand envía {command} y devuelve objetivos y ejecución', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(missionExecute([true, false])))
    const data = await executeMissionCommand('att-1', 'pwd')
    const call = lastCall(fetchMock)
    expect(call.url).toBe(`${API}/missions/attempts/att-1/execute`)
    expect(call.body).toEqual({ command: 'pwd' })
    expect(data.objectives_completed).toBe(1)
    expect(data.all_objectives_met).toBe(false)
    expect(data.execution.status).toBe('success')
  })

  it('validateAttempt, requestHint, restartAttempt y abandonAttempt usan sus rutas', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(validation({ completed: false })))
    await validateAttempt('att-1')
    expect(lastCall(fetchMock).url).toBe(`${API}/missions/attempts/att-1/validate`)

    mockFetch(async () => jsonResponse(hintResponse(1)))
    const hints = await requestHint('att-1')
    expect(hints.hints_revealed).toEqual([expect.objectContaining({ level: 1 })])

    const restartMock = mockFetch(async () => jsonResponse(attemptView()))
    await restartAttempt('att-1')
    expect(lastCall(restartMock).url).toBe(`${API}/missions/attempts/att-1/restart`)

    const abandonMock = mockFetch(async () => jsonResponse(attemptView({ status: 'abandoned' })))
    const abandoned = await abandonAttempt('att-1')
    expect(lastCall(abandonMock).url).toBe(`${API}/missions/attempts/att-1/abandon`)
    expect(abandoned.status).toBe('abandoned')
  })

  it('validateAttempt admite el resumen de finalización', async () => {
    mockFetch(async () =>
      jsonResponse(
        validation({ completed: true, objectives_completed: 2, summary: completionSummary(), objectives: [] }),
      ),
    )
    const data = await validateAttempt('att-1')
    expect(data.summary?.xp_awarded).toBe(100)
  })
})

describe('missionsService: códigos de error', () => {
  it('reconoce 403 mission_locked', async () => {
    mockFetch(async () => errorResponse(403, { code: 'mission_locked', message: 'Bloqueada' }))
    const error = await capture(startMission('m02-explorador'))
    expect(isMissionLockedError(error)).toBe(true)
  })

  it('extrae el intento activo del 409 active_attempt_exists', async () => {
    mockFetch(async () =>
      errorResponse(409, {
        code: 'active_attempt_exists',
        message: 'Ya tienes una misión en curso',
        active_attempt_id: 'att-9',
        mission_id: 'm03-navegacion',
      }),
    )
    const error = await capture(startMission('m02-explorador'))
    expect(activeAttemptConflict(error)).toEqual({ active_attempt_id: 'att-9', mission_id: 'm03-navegacion' })
  })

  it('un 409 distinto no se confunde con el conflicto de intento activo', async () => {
    mockFetch(async () => errorResponse(409, { code: 'attempt_not_active', message: 'No activo' }))
    const error = await capture(validateAttempt('att-1'))
    expect(activeAttemptConflict(error)).toBeNull()
    expect(isAttemptNotActiveError(error)).toBe(true)
  })

  it('reconoce 429 mission_rate_limited', async () => {
    mockFetch(async () => errorResponse(429, { code: 'mission_rate_limited', message: 'Demasiados intentos' }))
    const error = await capture(startMission('m01-primera-terminal'))
    expect(isMissionRateLimitedError(error)).toBe(true)
  })
})

describe('missionsService: confirmación de ayuda en pistas', () => {
  it('requestHint con acceptAssistance envía accept_assistance', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(hintResponse(1)))
    await requestHint('att-1', { acceptAssistance: true })
    expect(lastCall(fetchMock).body).toEqual({ accept_assistance: true })
  })

  it('requestHint sin confirmación no envía cuerpo', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(hintResponse(1)))
    await requestHint('att-1')
    expect(lastCall(fetchMock).body).toBeUndefined()
  })

  it('reconoce el 409 assistance_confirmation_required, distinto de attempt_not_active', async () => {
    mockFetch(async () => errorResponse(409, { code: 'assistance_confirmation_required', message: 'Confirma la ayuda' }))
    const error = await capture(requestHint('att-1'))
    expect(isAssistanceConfirmationRequiredError(error)).toBe(true)
    expect(isAttemptNotActiveError(error)).toBe(false)
  })
})
