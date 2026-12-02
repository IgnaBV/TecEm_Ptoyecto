import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { completionSummary } from '../../test/missionFixtures.ts'
import { adaptiveBonus } from '../../test/rankingFixtures.ts'
import type { CompletionSummary } from '../../types/missions.ts'
import { MissionSummaryDialog } from './MissionSummaryDialog.tsx'

function renderDialog(summary: CompletionSummary) {
  return render(
    <MemoryRouter>
      <MissionSummaryDialog
        summary={summary}
        missionTitle="Explorador"
        objectivesCompleted={2}
        objectivesTotal={2}
        nextMissionTitle={null}
        nextPending={false}
        nextError={null}
        onNext={vi.fn()}
        onBack={vi.fn()}
        onClose={vi.fn()}
      />
    </MemoryRouter>,
  )
}

describe('MissionSummaryDialog: bonificación adaptativa', () => {
  it('muestra el desglose cuando el backend aplicó un bono', () => {
    renderDialog(completionSummary({ xp_awarded: 125, base_xp: 100, bonus_xp: 25, adaptive_bonus: adaptiveBonus() }))
    expect(screen.getByText('Bonificación adaptativa: +25 XP')).toBeInTheDocument()
    expect(screen.getByText('100 XP base + 25 XP extra (25 % de la misión).')).toBeInTheDocument()
    expect(screen.getByText('Impulso por tu posición en el ranking')).toBeInTheDocument()
  })

  it('no muestra el bloque si no hubo bono', () => {
    renderDialog(completionSummary({ adaptive_bonus: adaptiveBonus({ status: 'model_unavailable', bonus_xp: 0 }) }))
    expect(screen.queryByText(/Bonificación adaptativa/)).toBeNull()
  })
})
