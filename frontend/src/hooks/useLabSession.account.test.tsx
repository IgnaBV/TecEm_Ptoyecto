import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it } from 'vitest'
import { AuthProvider } from '../auth/AuthProvider.tsx'
import { getLastCopied, setLastCopied } from '../features/lab/copyBuffer.ts'
import { CSRF_TOKEN } from '../test/authFixtures.ts'
import { jsonResponse } from '../test/fixtures.ts'
import { mockLabBackend, type FakeLabBackend } from '../test/labFixtures.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { LAB_STORAGE_KEY, useLabSession } from './useLabSession.ts'

let backend: FakeLabBackend

function AccountWrapper({ children }: { children: ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>
}

function storeGuest(sessionId: string, token: string) {
  window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId, token }))
}

function storedGuest() {
  return JSON.parse(window.localStorage.getItem(LAB_STORAGE_KEY) ?? 'null') as unknown
}

function renderAccountLab() {
  return renderHook(
    () => {
      const lab = useLabSession()
      const auth = useAuth()
      return { lab, auth }
    },
    { wrapper: AccountWrapper },
  )
}

async function renderOnline() {
  const hook = renderAccountLab()
  await waitFor(() => expect(hook.result.current.lab.connection).toBe('online'))
  return hook
}

const labCalls = () => backend.calls.filter((call) => call.path.startsWith('/lab/'))
const claimCalls = () => backend.calls.filter((call) => call.path.endsWith('/claim'))

beforeEach(() => {
  backend = mockLabBackend()
  backend.signedIn = true
})

describe('useLabSession con cuenta: laboratorio personal', () => {
  it('sin personal ni invitado crea el personal con POST /lab/me y sin X-Lab-Token', async () => {
    const { result } = await renderOnline()

    expect(result.current.lab.personal).toBe(true)
    expect(result.current.lab.session?.sessionId).toBe('pers-1')
    expect(result.current.lab.linkPrompt).toBeNull()
    expect(backend.calls.some((call) => call.path === '/lab/sessions' && call.method === 'POST')).toBe(false)
    expect(labCalls().every((call) => call.headers['X-Lab-Token'] === undefined)).toBe(true)
    const create = backend.calls.find((call) => call.path === '/lab/me' && call.method === 'POST')
    expect(create?.headers['X-CSRF-Token']).toBe(CSRF_TOKEN)
    expect(storedGuest()).toBeNull()
  })

  it('con laboratorio personal existente lo usa sin X-Lab-Token ni aviso', async () => {
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')

    const { result } = await renderOnline()
    expect(result.current.lab.session?.sessionId).toBe('pers-9')
    expect(result.current.lab.personal).toBe(true)
    expect(result.current.lab.linkPrompt).toBeNull()

    await act(async () => {
      await result.current.lab.execute('ls')
    })
    const execute = backend.calls.find((call) => call.path === '/lab/sessions/pers-9/execute')
    expect(execute?.headers['X-Lab-Token']).toBeUndefined()
    expect(execute?.headers['X-CSRF-Token']).toBe(CSRF_TOKEN)
  })

  it('con invitado guardado y sin personal sigue como invitado y ofrece elegir', async () => {
    backend.sessions.set('sess-g', 'tok-g')
    storeGuest('sess-g', 'tok-g')

    const { result } = await renderOnline()

    expect(result.current.lab.session?.sessionId).toBe('sess-g')
    expect(result.current.lab.personal).toBe(false)
    expect(result.current.lab.linkPrompt).toBe('choose')
    expect(backend.calls.some((call) => call.path === '/lab/me' && call.method === 'POST')).toBe(false)
  })

  it('"Empezar un laboratorio personal nuevo" crea el personal y deja el invitado intacto', async () => {
    backend.sessions.set('sess-g', 'tok-g')
    storeGuest('sess-g', 'tok-g')
    const { result } = await renderOnline()

    await act(async () => {
      await result.current.lab.startPersonalLab()
    })

    expect(result.current.lab.personal).toBe(true)
    expect(result.current.lab.session?.sessionId).toBe('pers-1')
    expect(result.current.lab.linkPrompt).toBeNull()
    expect(storedGuest()).toEqual({ sessionId: 'sess-g', token: 'tok-g' })
  })

  it('"Vincular" envía el claim con X-Lab-Token, borra el invitado y pasa a personal', async () => {
    backend.sessions.set('sess-g', 'tok-g')
    storeGuest('sess-g', 'tok-g')
    const { result } = await renderOnline()

    await act(async () => {
      await result.current.lab.linkGuestLab()
    })

    const claim = claimCalls()[0]
    expect(claim?.path).toBe('/lab/sessions/sess-g/claim')
    expect(claim?.headers['X-Lab-Token']).toBe('tok-g')
    expect(claim?.headers['X-CSRF-Token']).toBe(CSRF_TOKEN)
    expect(claim?.body).toEqual({ replace_active: false })
    expect(storedGuest()).toBeNull()
    expect(result.current.lab.personal).toBe(true)
    expect(result.current.lab.session?.sessionId).toBe('sess-g')
    expect(result.current.lab.linkPrompt).toBeNull()
    expect(backend.personalId).toBe('sess-g')
  })

  it('con personal e invitado guardado ofrece vincular; el 409 abre el conflicto y "Mantener" no toca nada', async () => {
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    backend.sessions.set('sess-g', 'tok-g')
    storeGuest('sess-g', 'tok-g')
    const { result } = await renderOnline()
    expect(result.current.lab.linkPrompt).toBe('offer')
    expect(result.current.lab.session?.sessionId).toBe('pers-9')

    await act(async () => {
      await result.current.lab.linkGuestLab()
    })

    expect(result.current.lab.conflictOpen).toBe(true)
    expect(result.current.lab.session?.sessionId).toBe('pers-9')
    expect(storedGuest()).toEqual({ sessionId: 'sess-g', token: 'tok-g' })

    act(() => result.current.lab.keepPersonalLab())
    expect(result.current.lab.conflictOpen).toBe(false)
    expect(result.current.lab.linkPrompt).toBe('offer')
    expect(storedGuest()).toEqual({ sessionId: 'sess-g', token: 'tok-g' })
    expect(backend.personalId).toBe('pers-9')
  })

  it('"Usar este laboratorio y archivar el anterior" reclama con replace_active=true sin borrar el personal', async () => {
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    backend.sessions.set('sess-g', 'tok-g')
    storeGuest('sess-g', 'tok-g')
    const { result } = await renderOnline()

    await act(async () => {
      await result.current.lab.linkGuestLab()
    })
    await act(async () => {
      await result.current.lab.replaceAndLinkGuestLab()
    })

    expect(claimCalls().at(-1)?.body).toEqual({ replace_active: true })
    expect(result.current.lab.conflictOpen).toBe(false)
    expect(result.current.lab.session?.sessionId).toBe('sess-g')
    expect(result.current.lab.personal).toBe(true)
    expect(storedGuest()).toBeNull()
    expect(backend.personalId).toBe('sess-g')
    expect(backend.personalIds.has('pers-9')).toBe(true)
  })

  it('un invitado con token inválido no se puede vincular: se olvida y se muestra el error', async () => {
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    backend.sessions.set('sess-g', 'bueno')
    storeGuest('sess-g', 'malo')
    const { result } = await renderOnline()

    await act(async () => {
      await result.current.lab.linkGuestLab()
    })

    expect(result.current.lab.linkError).toBe('Token no válido')
    expect(result.current.lab.linkPrompt).toBeNull()
    expect(storedGuest()).toBeNull()
    expect(result.current.lab.session?.sessionId).toBe('pers-9')
  })

  it('un 401 del laboratorio personal pasa a invitado con aviso de caducidad', async () => {
    backend.onPersonalLab = () => jsonResponse({ detail: { code: 'not_authenticated', message: 'Debes iniciar sesión.' } }, 401)

    const { result } = await renderOnline()

    expect(result.current.auth.status).toBe('guest')
    expect(result.current.auth.sessionExpired).toBe(true)
    expect(result.current.lab.personal).toBe(false)
    expect(result.current.lab.session?.sessionId).toBe('sess-1')
  })

  it('cerrar sesión limpia el comando copiado, vuelve a invitado y no borra el laboratorio personal', async () => {
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    const { result } = await renderOnline()
    expect(result.current.lab.session?.sessionId).toBe('pers-9')
    const epoch = result.current.lab.epoch
    setLastCopied('ls -la')

    await act(async () => {
      await result.current.auth.logout()
    })

    await waitFor(() => expect(result.current.lab.session?.sessionId).toBe('sess-1'))
    expect(result.current.lab.personal).toBe(false)
    expect(result.current.lab.epoch).toBeGreaterThan(epoch)
    expect(getLastCopied()).toBe('')
    expect(backend.personalId).toBe('pers-9')
    expect(backend.personalIds.has('pers-9')).toBe(true)
  })
})
