import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { EXECUTION_NOT_FOUND_MESSAGE, RATE_LIMITED_MESSAGE, TUTOR_OFFLINE_MESSAGE } from '../services/tutorService.ts'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { API } from '../test/labFixtures.ts'
import { tutorResponse, tutorSuggestions } from '../test/tutorFixtures.ts'
import type { LabCredentials } from '../types/lab.ts'
import { getLastCopied, setLastCopied } from '../features/lab/copyBuffer.ts'
import { useTutor, type UseTutorOptions } from './useTutor.ts'

const CREDS: LabCredentials = { sessionId: 'sess-1', token: 'tok' }
const SUGGESTIONS = `${API}/lab/sessions/sess-1/tutor/suggestions`
const MESSAGE = `${API}/lab/sessions/sess-1/tutor/message`
const EXPLAIN = `${API}/lab/sessions/sess-1/tutor/explain-error`

type Route = (url: string, method: string, body: unknown) => Response | Promise<Response>

/** Enruta las llamadas de fetch por URL y devuelve el mock para inspeccionarlo. */
function routeFetch(route: Route) {
  return mockFetch(async (input, init) => {
    const body = typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    return route(String(input), init?.method ?? 'GET', body)
  })
}

function defaultRoute(overrides: Partial<Record<string, Route>> = {}): Route {
  return (url, method, body) => {
    const custom = overrides[url]
    if (custom) return custom(url, method, body)
    if (url === SUGGESTIONS) return jsonResponse(tutorSuggestions())
    if (url === MESSAGE) return jsonResponse(tutorResponse())
    if (url === EXPLAIN) return jsonResponse(tutorResponse({ response_type: 'error_explanation', command: null, can_insert: false }))
    return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
  }
}

function options(overrides: Partial<UseTutorOptions> = {}): UseTutorOptions {
  return {
    sessionId: 'sess-1',
    epoch: 1,
    connection: 'online',
    open: true,
    historyLength: 0,
    getCredentials: () => CREDS,
    ...overrides,
  }
}

function countCalls(fetchMock: ReturnType<typeof mockFetch>, url: string) {
  return fetchMock.mock.calls.filter(([input]) => String(input) === url).length
}

function deferred<T>() {
  let resolve: (value: T) => void = () => {}
  const promise = new Promise<T>((res) => (resolve = res))
  return { promise, resolve }
}

describe('useTutor · sugerencias', () => {
  it('no pide sugerencias con el panel cerrado y sí al abrirlo', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ open: false }),
    })
    expect(countCalls(fetchMock, SUGGESTIONS)).toBe(0)
    expect(result.current.suggestionsStatus).toBe('idle')

    rerender(options({ open: true }))
    await waitFor(() => expect(result.current.suggestions).toHaveLength(3))
    expect(result.current.suggestionsStatus).toBe('ready')
    expect(result.current.availability).toBe('available')
  })

  it('vuelve a pedir sugerencias cuando cambia el historial con el panel abierto', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ historyLength: 0 }),
    })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    expect(countCalls(fetchMock, SUGGESTIONS)).toBe(1)

    rerender(options({ historyLength: 2 }))
    await waitFor(() => expect(countCalls(fetchMock, SUGGESTIONS)).toBe(2))
  })

  it('model_available=false se muestra como sin modelo', async () => {
    routeFetch(defaultRoute({ [SUGGESTIONS]: () => jsonResponse(tutorSuggestions({ model_available: false })) }))
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.availability).toBe('no_model'))
  })
})

describe('useTutor · conversación', () => {
  it('envía un mensaje y guarda la pregunta y la respuesta', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))

    let sent = false
    act(() => {
      sent = result.current.send('  crea una carpeta llamada proyectos  ')
    })
    expect(sent).toBe(true)

    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    expect(result.current.entries[0]).toMatchObject({ role: 'user', text: 'crea una carpeta llamada proyectos' })
    expect(result.current.entries[1]).toMatchObject({ role: 'tutor' })
    const call = fetchMock.mock.calls.find(([input]) => String(input) === MESSAGE)
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ message: 'crea una carpeta llamada proyectos' })
    const headers = (call?.[1]?.headers ?? {}) as Record<string, string>
    expect(headers['X-Lab-Token']).toBe('tok')
  })

  it('muestra el estado de envío y no acepta otra pregunta mientras espera', async () => {
    const pending = deferred<Response>()
    routeFetch(defaultRoute({ [MESSAGE]: () => pending.promise }))
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })

    act(() => {
      result.current.send('hola')
    })
    expect(result.current.status).toBe('sending')
    let second = true
    act(() => {
      second = result.current.send('otra')
    })
    expect(second).toBe(false)

    await act(async () => {
      pending.resolve(jsonResponse(tutorResponse()))
    })
    await waitFor(() => expect(result.current.status).toBe('idle'))
    expect(result.current.entries.filter((entry) => entry.role === 'user')).toHaveLength(1)
  })

  it('rechaza mensajes vacíos o de más de 300 caracteres sin llamar al backend', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })

    act(() => {
      expect(result.current.send('   ')).toBe(false)
      expect(result.current.send('a'.repeat(301))).toBe(false)
    })
    expect(countCalls(fetchMock, MESSAGE)).toBe(0)
  })

  it('envía un tema de la ayuda rápida con {topic}', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))

    act(() => {
      result.current.pickSuggestion(tutorSuggestions().suggestions[0]!)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    expect(result.current.entries[0]).toMatchObject({ role: 'user', text: '¿Qué comandos puedo usar?' })
    const call = fetchMock.mock.calls.find(([input]) => String(input) === MESSAGE)
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ topic: 'commands' })
  })

  it('explica un error con {execution_id}', async () => {
    const fetchMock = routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })

    act(() => {
      result.current.explainError('exec-1')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const call = fetchMock.mock.calls.find(([input]) => String(input) === EXPLAIN)
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ execution_id: 'exec-1' })
    expect(result.current.entries[1]).toMatchObject({ role: 'tutor' })
  })

  it('limpia la conversación con clear', async () => {
    routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))

    act(() => result.current.clear())
    expect(result.current.entries).toEqual([])
  })
})

describe('useTutor · errores', () => {
  it('un 429 muestra un error con Reintentar que vuelve a enviar la misma pregunta', async () => {
    let calls = 0
    routeFetch(
      defaultRoute({
        [MESSAGE]: () => {
          calls += 1
          return calls === 1
            ? jsonResponse({ detail: { code: 'tutor_rate_limited', message: 'despacio' } }, 429)
            : jsonResponse(tutorResponse())
        },
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })

    act(() => {
      result.current.send('crea algo')
    })
    await waitFor(() => expect(result.current.error).not.toBeNull())
    expect(result.current.error?.message).toBe(RATE_LIMITED_MESSAGE)
    expect(result.current.status).toBe('idle')

    act(() => result.current.retry())
    // retry limpia el error de forma síncrona; la condición real es la respuesta del reintento.
    await waitFor(() => expect(result.current.entries.filter((entry) => entry.role === 'tutor')).toHaveLength(1))
    expect(result.current.error).toBeNull()
    expect(result.current.status).toBe('idle')
    expect(calls).toBe(2)
  })

  it('descartar el error lo oculta', async () => {
    routeFetch(defaultRoute({ [MESSAGE]: () => jsonResponse({ detail: { code: 'tutor_rate_limited', message: 'x' } }, 429) }))
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.error).not.toBeNull())

    act(() => result.current.dismissError())
    expect(result.current.error).toBeNull()
  })

  it('un fallo de red deja el tutor sin conexión y permite reintentar', async () => {
    let online = false
    routeFetch(
      defaultRoute({
        [MESSAGE]: () => {
          if (!online) throw new TypeError('Failed to fetch')
          return jsonResponse(tutorResponse())
        },
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.availability).toBe('offline'))
    expect(result.current.error?.message).toBe(TUTOR_OFFLINE_MESSAGE)

    online = true
    act(() => result.current.retry())
    await waitFor(() => expect(result.current.availability).toBe('available'))
    expect(result.current.error).toBeNull()
  })

  it('execution_not_found refresca las sugerencias', async () => {
    const fetchMock = routeFetch(
      defaultRoute({
        [EXPLAIN]: () => jsonResponse({ detail: { code: 'execution_not_found', message: 'no' } }, 404),
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    const before = countCalls(fetchMock, SUGGESTIONS)

    act(() => {
      result.current.explainError('viejo')
    })
    await waitFor(() => expect(result.current.error?.message).toBe(EXECUTION_NOT_FOUND_MESSAGE))
    await waitFor(() => expect(countCalls(fetchMock, SUGGESTIONS)).toBe(before + 1))
  })

  it('si la sesión ya no es válida avisa para reconectar', async () => {
    routeFetch(defaultRoute({ [MESSAGE]: () => jsonResponse({ detail: { code: 'lab_token_invalid', message: 'x' } }, 403) }))
    const onSessionInvalid = vi.fn()
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ onSessionInvalid }),
    })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(onSessionInvalid).toHaveBeenCalledTimes(1))
  })

  it('un mensaje con model_unavailable deja el tutor sin modelo', async () => {
    routeFetch(
      defaultRoute({
        [MESSAGE]: () =>
          jsonResponse(
            tutorResponse({
              status: 'model_unavailable',
              response_type: 'abstention',
              source: 'rules',
              command: null,
              can_insert: false,
            }),
          ),
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.availability).toBe('no_model'))
  })
})

describe('useTutor · aislamiento por sesión y época', () => {
  it('el último comando copiado se borra al limpiar y al reiniciar el laboratorio', async () => {
    routeFetch(defaultRoute())
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })

    setLastCopied('mkdir proyectos')
    act(() => result.current.clear())
    expect(getLastCopied()).toBe('')

    setLastCopied('mkdir proyectos')
    rerender(options({ epoch: 2 }))
    expect(getLastCopied()).toBe('')

    setLastCopied('mkdir proyectos')
    rerender(options({ sessionId: 'sess-2', epoch: 2 }))
    expect(getLastCopied()).toBe('')
  })

  it('la conversación se vacía al cambiar la época (reinicio o sesión nueva)', async () => {
    routeFetch(defaultRoute())
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))

    rerender(options({ epoch: 2 }))
    expect(result.current.entries).toEqual([])
    expect(result.current.error).toBeNull()
  })

  it('la conversación se vacía al cambiar de sesión', async () => {
    routeFetch(defaultRoute())
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))

    rerender(options({ sessionId: 'sess-2' }))
    expect(result.current.entries).toEqual([])
  })

  it('una respuesta que llega tras cambiar de época no aparece en la conversación nueva', async () => {
    const pending = deferred<Response>()
    routeFetch(defaultRoute({ [MESSAGE]: () => pending.promise }))
    const { result, rerender } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    act(() => {
      result.current.send('hola')
    })
    rerender(options({ epoch: 2 }))

    await act(async () => {
      pending.resolve(jsonResponse(tutorResponse()))
    })
    expect(result.current.entries).toEqual([])
    expect(result.current.status).toBe('idle')
  })
})

describe('useTutor · ayuda sobre la misión', () => {
  const QUESTION = 'dame todos los comandos para completar esta misión'

  /** Primera llamada: confirmación; con accept_assistance: orientación. */
  function assistanceRoute(onMessage?: (body: unknown) => void): Route {
    return defaultRoute({
      [MESSAGE]: (_url, _method, body) => {
        onMessage?.(body)
        const accepted = (body as { accept_assistance?: boolean }).accept_assistance === true
        return jsonResponse(
          accepted
            ? tutorResponse({
                response_type: 'solution_guidance',
                assistance: 'solution_request',
                message: 'Plan conceptual.',
                command: null,
                can_insert: false,
                autonomy_affected: true,
              })
            : tutorResponse({
                status: 'clarification_required',
                response_type: 'assistance_confirmation',
                assistance: 'solution_request',
                message: 'Si te ayudo, perderás la bonificación.',
                command: null,
                can_insert: false,
              }),
        )
      },
    })
  }

  it('una pregunta que requiere confirmación crea una entrada con la pregunta original', async () => {
    routeFetch(assistanceRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))

    act(() => {
      result.current.send(QUESTION)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const confirmation = result.current.entries[1]
    expect(confirmation).toMatchObject({ role: 'tutor', question: QUESTION })
    expect(confirmation?.role === 'tutor' && confirmation.response.response_type).toBe('assistance_confirmation')
  })

  it('"Recibir ayuda" reenvía la pregunta original con accept_assistance y conserva la conversación', async () => {
    const bodies: unknown[] = []
    const fetchMock = routeFetch(assistanceRoute((body) => bodies.push(body)))
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send(QUESTION)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const confirmationId = result.current.entries[1]?.id ?? -1

    let accepted = false
    act(() => {
      accepted = result.current.acceptAssistance(confirmationId)
    })
    expect(accepted).toBe(true)
    await waitFor(() => expect(result.current.entries).toHaveLength(3))

    expect(bodies[1]).toEqual({ message: QUESTION, accept_assistance: true })
    expect(countCalls(fetchMock, MESSAGE)).toBe(2)
    expect(result.current.entries[1]).toMatchObject({ role: 'tutor', assistance: 'accepted' })
    expect(result.current.entries[2]).toMatchObject({
      role: 'tutor',
      response: { response_type: 'solution_guidance' },
    })
    // La pregunta no se duplica en la conversación.
    expect(result.current.entries.filter((entry) => entry.role === 'user')).toHaveLength(1)
  })

  it('"Continuar por mi cuenta" marca la confirmación sin enviar nada', async () => {
    const fetchMock = routeFetch(assistanceRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send(QUESTION)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const confirmationId = result.current.entries[1]?.id ?? -1

    act(() => {
      result.current.declineAssistance(confirmationId)
    })
    expect(result.current.entries).toHaveLength(2)
    expect(result.current.entries[1]).toMatchObject({ role: 'tutor', assistance: 'declined' })
    expect(countCalls(fetchMock, MESSAGE)).toBe(1)
    expect(result.current.status).toBe('idle')
  })

  it('una confirmación ya aceptada no se puede aceptar de nuevo', async () => {
    const fetchMock = routeFetch(assistanceRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send(QUESTION)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const confirmationId = result.current.entries[1]?.id ?? -1
    act(() => {
      result.current.acceptAssistance(confirmationId)
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(3))

    let again = true
    act(() => {
      again = result.current.acceptAssistance(confirmationId)
    })
    expect(again).toBe(false)
    expect(countCalls(fetchMock, MESSAGE)).toBe(2)
  })

  it('avisa cuando una respuesta hace perder la bonificación por autonomía', async () => {
    const onAutonomyAffected = vi.fn()
    routeFetch(
      defaultRoute({
        [MESSAGE]: () => jsonResponse(tutorResponse({ response_type: 'mission_guidance', assistance: 'contextual', autonomy_affected: true })),
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ onAutonomyAffected }),
    })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send('¿qué comando necesito?')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    expect(onAutonomyAffected).toHaveBeenCalledTimes(1)
  })

  it('no avisa de autonomía si la respuesta no ha costado la bonificación', async () => {
    const onAutonomyAffected = vi.fn()
    routeFetch(defaultRoute())
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ onAutonomyAffected }),
    })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send('¿para qué sirve mkdir?')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    expect(onAutonomyAffected).not.toHaveBeenCalled()
  })
})


describe('useTutor · "Ver cómo avanzar" y pedidos sin intento activo', () => {
  const DIAGNOSIS = {
    kind: 'command_not_found',
    execution_id: 'exec-9',
    raw_input: 'cat notas.txt',
    status: 'error',
    exit_code: 1,
    stderr: 'cat: notas.txt: No such file',
  }

  it('"Ver cómo avanzar" repite explain-error con el mismo execution_id y accept_assistance', async () => {
    const bodies: unknown[] = []
    routeFetch(
      defaultRoute({
        [EXPLAIN]: (_url, _method, body) => {
          bodies.push(body)
          const accepted = (body as { accept_assistance?: boolean }).accept_assistance === true
          return jsonResponse(
            accepted
              ? tutorResponse({
                  response_type: 'mission_guidance',
                  assistance: 'contextual',
                  objective_description: 'Crear la carpeta proyectos',
                  assistance_level: 1,
                  command: null,
                  can_insert: false,
                  autonomy_affected: true,
                })
              : tutorResponse({
                  response_type: 'error_explanation',
                  command: null,
                  can_insert: false,
                  assistance_offer: true,
                  diagnosis: DIAGNOSIS,
                }),
          )
        },
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))

    act(() => {
      result.current.explainError('exec-9')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    const explained = result.current.entries[1]
    expect(explained).toMatchObject({ role: 'tutor', explainExecutionId: 'exec-9' })
    const explainedId = explained?.id ?? -1

    let started = false
    act(() => {
      started = result.current.requestGuidance(explainedId)
    })
    expect(started).toBe(true)
    await waitFor(() => expect(result.current.entries).toHaveLength(4))

    expect(bodies[0]).toEqual({ execution_id: 'exec-9' })
    expect(bodies[1]).toEqual({ execution_id: 'exec-9', accept_assistance: true })
    expect(result.current.entries[2]).toMatchObject({ role: 'user', text: 'Ver cómo avanzar' })
    expect(result.current.entries[3]).toMatchObject({ role: 'tutor', response: { response_type: 'mission_guidance' } })
    expect(result.current.entries[1]).toMatchObject({ guidanceRequested: true })

    // Una segunda petición sobre el mismo diagnóstico no se envía.
    let again = true
    act(() => {
      again = result.current.requestGuidance(explainedId)
    })
    expect(again).toBe(false)
  })

  it('no ofrece orientación si el diagnóstico no trae oferta', async () => {
    routeFetch(defaultRoute({ [EXPLAIN]: () => jsonResponse(tutorResponse({ response_type: 'error_explanation', command: null, can_insert: false })) }))
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), { initialProps: options() })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.explainError('exec-9')
    })
    await waitFor(() => expect(result.current.entries).toHaveLength(2))
    let started = true
    act(() => {
      started = result.current.requestGuidance(result.current.entries[1]?.id ?? -1)
    })
    expect(started).toBe(false)
  })

  it('409 attempt_not_active: mensaje fijo, sin reintento y avisa para refrescar el intento', async () => {
    const onAttemptNotActive = vi.fn()
    routeFetch(
      defaultRoute({
        [MESSAGE]: () => jsonResponse({ detail: { code: 'attempt_not_active', message: 'Intento no activo' } }, 409),
      }),
    )
    const { result } = renderHook((props: UseTutorOptions) => useTutor(props), {
      initialProps: options({ onAttemptNotActive }),
    })
    await waitFor(() => expect(result.current.suggestionsStatus).toBe('ready'))
    act(() => {
      result.current.send('¿qué comando necesito?')
    })
    await waitFor(() => expect(result.current.error).not.toBeNull())
    expect(result.current.error).toMatchObject({ message: 'Este intento ya no está activo.', retryable: false })
    expect(onAttemptNotActive).toHaveBeenCalledTimes(1)
  })
})
