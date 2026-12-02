import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { AuthProvider } from '../auth/AuthProvider.tsx'
import { LAB_STORAGE_KEY } from '../hooks/useLabSession.ts'
import { mockLabBackend, type FakeLabBackend } from '../test/labFixtures.ts'
import { FakeTerminal } from '../test/xtermMock.ts'
import { LaboratorioPage } from './LaboratorioPage.tsx'

let backend: FakeLabBackend

function renderPage() {
  render(
    <AuthProvider>
      <LaboratorioPage />
    </AuthProvider>,
  )
  return waitFor(() => expect(screen.getByTestId('lab-connection')).toHaveTextContent('En línea'))
}

beforeEach(() => {
  FakeTerminal.reset()
  backend = mockLabBackend()
  backend.signedIn = true
})

describe('LaboratorioPage con cuenta', () => {
  it('indica que el laboratorio activo es el personal', async () => {
    await renderPage()
    expect(screen.getByTestId('lab-kind')).toHaveTextContent('Laboratorio personal')
  })

  it('sin cuenta indica que el laboratorio es de invitado', async () => {
    backend.signedIn = false
    render(<LaboratorioPage />)
    await waitFor(() => expect(screen.getByTestId('lab-connection')).toHaveTextContent('En línea'))
    expect(screen.getByTestId('lab-kind')).toHaveTextContent('Invitado')
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('con invitado guardado y sin personal ofrece vincular o empezar uno nuevo', async () => {
    const user = userEvent.setup()
    backend.sessions.set('sess-g', 'tok-g')
    window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId: 'sess-g', token: 'tok-g' }))
    await renderPage()

    const notice = screen.getByText(/Tienes un laboratorio de invitado/).closest('[role="status"]') as HTMLElement
    expect(notice).toHaveTextContent('Tienes un laboratorio de invitado')
    expect(within(notice).getByRole('button', { name: 'Vincular este laboratorio a mi cuenta' })).toBeInTheDocument()

    await user.click(within(notice).getByRole('button', { name: 'Empezar un laboratorio personal nuevo' }))
    await waitFor(() => expect(screen.getByTestId('lab-kind')).toHaveTextContent('Laboratorio personal'))
    expect(screen.queryByText(/Tienes un laboratorio de invitado/)).toBeNull()
  })

  it('con personal e invitado guardado, el conflicto abre el diálogo y "Mantener" lo cierra', async () => {
    const user = userEvent.setup()
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    backend.sessions.set('sess-g', 'tok-g')
    window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId: 'sess-g', token: 'tok-g' }))
    await renderPage()

    await user.click(screen.getByRole('button', { name: 'Vincular este laboratorio a mi cuenta' }))

    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un laboratorio personal' })
    expect(within(dialog).getByRole('button', { name: 'Usar este laboratorio y archivar el anterior' })).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: 'Mantener mi laboratorio personal' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(window.localStorage.getItem(LAB_STORAGE_KEY)).not.toBeNull()
  })

  it('"Usar este laboratorio y archivar el anterior" vincula el invitado y muestra su indicador', async () => {
    const user = userEvent.setup()
    backend.personalId = 'pers-9'
    backend.personalIds.add('pers-9')
    backend.sessions.set('sess-g', 'tok-g')
    window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify({ sessionId: 'sess-g', token: 'tok-g' }))
    await renderPage()

    await user.click(screen.getByRole('button', { name: 'Vincular este laboratorio a mi cuenta' }))
    const dialog = await screen.findByRole('dialog', { name: 'Ya tienes un laboratorio personal' })
    await user.click(within(dialog).getByRole('button', { name: 'Usar este laboratorio y archivar el anterior' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(screen.getByTestId('lab-kind')).toHaveTextContent('Laboratorio personal')
    expect(window.localStorage.getItem(LAB_STORAGE_KEY)).toBeNull()
    expect(backend.personalIds.has('pers-9')).toBe(true)
  })
})
