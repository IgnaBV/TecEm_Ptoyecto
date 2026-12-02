import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { jsonResponse } from '../test/fixtures.ts'
import { executeResponse, mockLabBackend } from '../test/labFixtures.ts'
import { LAB_STORAGE_KEY, LabExecuteError, NEW_SESSION_NOTICE, useLabSession } from './useLabSession.ts'

function storeSession(sessionId: string, token: string) {
  window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId, token }))
}

function stored() {
  return JSON.parse(window.localStorage.getItem(LAB_STORAGE_KEY) ?? 'null') as unknown
}

async function renderConnected() {
  const hook = renderHook(() => useLabSession())
  await waitFor(() => expect(hook.result.current.connection).toBe('online'))
  await waitFor(() => expect(hook.result.current.filesystem).not.toBeNull())
  return hook
}

describe('useLabSession', () => {
  it('sin sesión guardada crea una nueva y la guarda en localStorage', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()

    expect(result.current.session).toMatchObject({ sessionId: 'sess-1', promptPath: '~' })
    expect(result.current.epoch).toBe(1)
    expect(result.current.notice).toBeNull()
    expect(stored()).toEqual({ sessionId: 'sess-1', token: 'tok-1' })
    expect(backend.calls.filter((c) => c.method === 'POST' && c.path === '/lab/sessions')).toHaveLength(1)
  })

  it('recupera la sesión guardada con GET y el token', async () => {
    const backend = mockLabBackend()
    backend.sessions.set('previa', 'tok-previo')
    storeSession('previa', 'tok-previo')

    const { result } = await renderConnected()

    expect(result.current.session?.sessionId).toBe('previa')
    expect(result.current.notice).toBeNull()
    const get = backend.calls.find((c) => c.path === '/lab/sessions/previa' && c.method === 'GET')
    expect(get?.headers['X-Lab-Token']).toBe('tok-previo')
    expect(backend.calls.some((c) => c.path === '/lab/sessions' && c.method === 'POST')).toBe(false)
  })

  it.each([
    ['inexistente (404)', 'otra', 'x'],
    ['con token incorrecto (403)', 'previa', 'malo'],
  ])('si la sesión guardada es %s crea una nueva y avisa', async (_label, id, token) => {
    const backend = mockLabBackend()
    backend.sessions.set('previa', 'bueno')
    storeSession(id, token)

    const { result } = await renderConnected()

    expect(result.current.session?.sessionId).toBe('sess-1')
    expect(result.current.notice).toBe(NEW_SESSION_NOTICE)
    expect(result.current.notice).toContain('Se creó un entorno nuevo')
    expect(stored()).toEqual({ sessionId: 'sess-1', token: 'tok-1' })

    act(() => result.current.dismissNotice())
    expect(result.current.notice).toBeNull()
  })

  it('ignora un valor corrupto en localStorage', async () => {
    mockLabBackend()
    window.localStorage.setItem(LAB_STORAGE_KEY, '{no-json')
    const { result } = await renderConnected()
    expect(result.current.session?.sessionId).toBe('sess-1')
  })

  it('execute actualiza el prompt y refresca el explorador cuando filesystem_changed', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()
    const fsCalls = () => backend.calls.filter((c) => c.path.endsWith('/filesystem')).length
    const before = fsCalls()

    await act(async () => {
      await result.current.execute('mkdir proyectos')
    })
    expect(fsCalls()).toBe(before + 1)
    const home = result.current.filesystem?.root.children?.[0]?.children?.[0]
    expect(home?.children?.map((n) => n.name)).toContain('proyectos')

    // ls no cambia nada: no se pide el árbol otra vez
    await act(async () => {
      await result.current.execute('ls')
    })
    expect(fsCalls()).toBe(before + 1)

    // cd cambia el directorio actual: se refresca y cambia el prompt
    await act(async () => {
      await result.current.execute('cd proyectos')
    })
    expect(fsCalls()).toBe(before + 2)
    expect(result.current.session).toMatchObject({
      currentDirectory: '/home/estudiante/proyectos',
      promptPath: '~/proyectos',
    })
    expect(result.current.history).toEqual(['mkdir proyectos', 'ls', 'cd proyectos'])
  })

  it('serializa las ejecuciones: rechaza una segunda mientras hay otra en curso', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()
    let release: (() => void) | undefined
    backend.onExecute = (command) =>
      new Promise((resolve) => {
        release = () => resolve(jsonResponse(executeResponse({ command })))
      })

    let first: Promise<unknown> | undefined
    act(() => {
      first = result.current.execute('ls')
    })
    await waitFor(() => expect(result.current.running).toBe(true))

    const second = await result.current.execute('pwd').catch((e: unknown) => e)
    expect(second).toBeInstanceOf(LabExecuteError)
    expect((second as LabExecuteError).kind).toBe('busy')
    expect(backend.calls.filter((c) => c.path.endsWith('/execute'))).toHaveLength(1)

    await act(async () => {
      release?.()
      await first
    })
    expect(result.current.running).toBe(false)
  })

  it('pasa a offline si la red falla y se recupera con retry', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()

    backend.offline = true
    const error = await act(async () => result.current.execute('ls').catch((e: unknown) => e))
    expect((error as LabExecuteError).kind).toBe('failed')
    expect(result.current.connection).toBe('offline')
    expect(result.current.error).toMatch(/No se pudo conectar/)

    backend.offline = false
    act(() => result.current.retry())
    await waitFor(() => expect(result.current.connection).toBe('online'))
    // Misma sesión: la terminal no se reinicia
    expect(result.current.session?.sessionId).toBe('sess-1')
    expect(result.current.epoch).toBe(1)
  })

  it('arranca offline si el backend no está disponible', async () => {
    const backend = mockLabBackend()
    backend.offline = true
    const { result } = renderHook(() => useLabSession())
    await waitFor(() => expect(result.current.connection).toBe('offline'))
    expect(result.current.session).toBeNull()
    expect(result.current.epoch).toBe(0)
  })

  it('si la sesión deja de ser válida al ejecutar, crea una nueva y avisa', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()
    backend.sessions.delete('sess-1')

    const error = await act(async () => result.current.execute('ls').catch((e: unknown) => e))

    expect((error as LabExecuteError).kind).toBe('session_renewed')
    expect(result.current.session?.sessionId).toBe('sess-2')
    expect(result.current.notice).toBe(NEW_SESSION_NOTICE)
    expect(result.current.epoch).toBe(2)
  })

  it('reset llama al backend, vuelve al home y cambia de época', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()
    await act(async () => {
      await result.current.execute('mkdir proyectos')
      await result.current.execute('cd proyectos')
    })

    await act(async () => {
      await result.current.reset()
    })

    const reset = backend.calls.find((c) => c.path.endsWith('/reset'))
    expect(reset?.body).toEqual({ confirm: true })
    expect(reset?.headers['X-Lab-Token']).toBe('tok-1')
    expect(result.current.session).toMatchObject({ sessionId: 'sess-1', promptPath: '~' })
    expect(result.current.epoch).toBe(2)
    const home = result.current.filesystem?.root.children?.[0]?.children?.[0]
    expect(home?.children?.map((n) => n.name)).not.toContain('proyectos')
  })

  it('loadCommands carga la lista una sola vez', async () => {
    const backend = mockLabBackend()
    const { result } = await renderConnected()
    act(() => result.current.loadCommands())
    await waitFor(() => expect(result.current.commandsStatus).toBe('ready'))
    act(() => result.current.loadCommands())
    expect(result.current.commands?.map((c) => c.name)).toEqual(['mkdir', 'help'])
    expect(backend.calls.filter((c) => c.path === '/lab/commands')).toHaveLength(1)
  })
})
