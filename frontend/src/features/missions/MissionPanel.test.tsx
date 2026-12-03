import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { attemptView, autonomy } from '../../test/missionFixtures.ts'
import type { AttemptView } from '../../types/missions.ts'
import { MissionPanel } from './MissionPanel.tsx'

const AUTONOMY_HEADING = /Bonificación por autonomía \(\+5 %\)/
const AUTONOMY_EXPLANATION =
  'La consigues si completas la misión por primera vez sin pistas ni ayuda del tutor sobre la misión y sin superar el límite de errores. Preguntar qué hace un comando no cuenta.'
const HINT_WARNING = 'Usar una pista hace perder la bonificación por autonomía.'
const CONFIRM_TITLE = '¿Quieres ayuda con la misión?'
const CONFIRM_MESSAGE =
  'Esta ayuda te orientará directamente sobre la misión. Si decides recibirla, dejarás de ser elegible para la bonificación por autonomía del 5 %. Tu XP base y las demás bonificaciones no se verán afectadas.'

function renderPanel(attempt: AttemptView, { hintConfirmationRequired = false }: { hintConfirmationRequired?: boolean } = {}) {
  const handlers = { onRequestHint: vi.fn((_acceptAssistance: boolean) => {}), onDismissHintConfirmation: vi.fn(() => {}) }
  render(
    <MissionPanel
      attempt={attempt}
      validation="idle"
      validationError={null}
      onRetryValidation={vi.fn()}
      actionError={null}
      hintPending={false}
      onRequestHint={handlers.onRequestHint}
      hintConfirmationRequired={hintConfirmationRequired}
      onDismissHintConfirmation={handlers.onDismissHintConfirmation}
      onRequestRestart={vi.fn()}
      onRequestAbandon={vi.fn()}
    />,
  )
  return handlers
}

describe('MissionPanel · estados de la bonificación por autonomía', () => {
  it.each([
    ['available', 'Disponible: aún no hay órdenes para evaluar.', 'text-fg'],
    ['unavailable', 'No disponible con la política de recompensas actual.', 'text-fg-muted'],
    ['earned', 'Obtenida al completar la misión.', 'text-success'],
    ['not_earned', 'No obtenida en esta misión.', 'text-fg-muted'],
  ] as const)('estado %s muestra su texto', (state, text, tone) => {
    renderPanel(attemptView({ autonomy: autonomy({ state, eligible: state !== 'not_earned' }) }))
    expect(screen.getByRole('heading', { name: AUTONOMY_HEADING })).toBeInTheDocument()
    expect(screen.getByText(AUTONOMY_EXPLANATION)).toBeInTheDocument()
    expect(screen.getByText(text)).toHaveClass(tone)
  })

  it('in_progress interpola los errores y el presupuesto', () => {
    renderPanel(attemptView({ autonomy: autonomy({ state: 'in_progress', errors: 1, error_budget: 2, commands_evaluated: 3 }) }))
    expect(
      screen.getByText('En progreso: 1 de 2 errores permitidos. Se confirma al completar la misión.'),
    ).toBeInTheDocument()
  })

  it('too_many_errors interpola los errores y avisa de que la XP base no cambia', () => {
    renderPanel(attemptView({ autonomy: autonomy({ state: 'too_many_errors', errors: 5, error_budget: 2 }) }))
    expect(
      screen.getByText('Precisión insuficiente: 5 errores (máximo 2). Tu XP base no cambia.'),
    ).toBeInTheDocument()
  })

  it('assisted explica que se puede seguir aprendiendo', () => {
    renderPanel(attemptView({ autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) }))
    expect(
      screen.getByText('Asistencia utilizada en esta misión. Puedes seguir aprendiendo y obtener toda la experiencia base.'),
    ).toBeInTheDocument()
  })

  it('en una repetición (state replay) no se muestra la sección ni el aviso de pistas', () => {
    renderPanel(attemptView({ is_replay: true, autonomy: autonomy({ state: 'replay' }) }))
    expect(screen.queryByRole('heading', { name: AUTONOMY_HEADING })).toBeNull()
    expect(screen.queryByText(/Bonificación por autonomía/)).toBeNull()
    expect(screen.queryByText(HINT_WARNING)).toBeNull()
  })

  it('junto a "Pedir pista" avisa de que una pista hace perder la bonificación mientras sea elegible', () => {
    renderPanel(attemptView())
    expect(screen.getByText(HINT_WARNING)).toBeInTheDocument()
  })

  it('sin elegibilidad no avisa de la pérdida de la bonificación en las pistas', () => {
    renderPanel(attemptView({ autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) }))
    expect(screen.queryByText(HINT_WARNING)).toBeNull()
  })
})

describe('MissionPanel · pistas', () => {
  it('cada pista muestra su nivel y "Tu XP base no cambia."', () => {
    renderPanel(
      attemptView({
        hints_revealed: [
          { level: 1, text: 'Piensa en la carpeta en la que estás.' },
          { level: 2, text: 'Busca un comando de la ayuda.' },
        ],
      }),
    )
    expect(screen.getByText('Pista 1 de 3 · Orientación')).toBeInTheDocument()
    expect(screen.getByText('Pista 2 de 3 · Comando')).toBeInTheDocument()
    expect(screen.getByText('Tu XP base no cambia.')).toBeInTheDocument()
  })

  it('con elegibilidad, "Pedir pista" abre la confirmación y no pide la pista todavía', async () => {
    const user = userEvent.setup()
    const { onRequestHint } = renderPanel(attemptView())
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    const dialog = screen.getByRole('dialog', { name: CONFIRM_TITLE })
    expect(within(dialog).getByText(CONFIRM_MESSAGE)).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Recibir ayuda' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Continuar por mi cuenta' })).toBeInTheDocument()
    expect(onRequestHint).not.toHaveBeenCalled()
  })

  it('"Recibir ayuda" pide la pista con la confirmación aceptada', async () => {
    const user = userEvent.setup()
    const { onRequestHint, onDismissHintConfirmation } = renderPanel(attemptView())
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    await user.click(screen.getByRole('button', { name: 'Recibir ayuda' }))
    expect(onRequestHint).toHaveBeenCalledWith(true)
    expect(onDismissHintConfirmation).toHaveBeenCalled()
    expect(screen.queryByRole('dialog', { name: CONFIRM_TITLE })).toBeNull()
  })

  it('"Continuar por mi cuenta" cierra la confirmación sin pedir ninguna pista', async () => {
    const user = userEvent.setup()
    const { onRequestHint } = renderPanel(attemptView())
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    await user.click(screen.getByRole('button', { name: 'Continuar por mi cuenta' }))
    expect(onRequestHint).not.toHaveBeenCalled()
    expect(screen.queryByRole('dialog', { name: CONFIRM_TITLE })).toBeNull()
  })

  it('sin elegibilidad la pista se pide directamente, sin confirmación', async () => {
    const user = userEvent.setup()
    const { onRequestHint } = renderPanel(attemptView({ autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) }))
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(onRequestHint).toHaveBeenCalledWith(false)
    expect(screen.queryByRole('dialog', { name: CONFIRM_TITLE })).toBeNull()
  })

  it('en una repetición la pista se pide directamente, sin confirmación', async () => {
    const user = userEvent.setup()
    const { onRequestHint } = renderPanel(attemptView({ is_replay: true, autonomy: autonomy({ state: 'replay' }) }))
    await user.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(onRequestHint).toHaveBeenCalledWith(false)
    expect(screen.queryByRole('dialog', { name: CONFIRM_TITLE })).toBeNull()
  })

  it('si el backend pide confirmación (409), se abre el diálogo aunque el cliente no lo esperara', async () => {
    const user = userEvent.setup()
    const { onRequestHint, onDismissHintConfirmation } = renderPanel(
      attemptView({ autonomy: autonomy({ state: 'assisted', eligible: false, assisted: true }) }),
      { hintConfirmationRequired: true },
    )
    const dialog = screen.getByRole('dialog', { name: CONFIRM_TITLE })
    await user.click(within(dialog).getByRole('button', { name: 'Recibir ayuda' }))
    expect(onRequestHint).toHaveBeenCalledWith(true)
    expect(onDismissHintConfirmation).toHaveBeenCalled()
  })

  it('sin pistas restantes no se abre confirmación: el botón queda deshabilitado', () => {
    renderPanel(
      attemptView({
        hints_revealed: [
          { level: 1, text: 'a' },
          { level: 2, text: 'b' },
          { level: 3, text: 'c' },
        ],
      }),
    )
    expect(screen.getByRole('button', { name: 'Pedir pista' })).toBeDisabled()
  })
})
