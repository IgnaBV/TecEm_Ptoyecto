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
