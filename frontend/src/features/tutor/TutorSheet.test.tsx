import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { TutorSheet } from './TutorSheet.tsx'

describe('TutorSheet', () => {
  it('se monta como hijo directo de document.body para escapar de contextos de apilamiento', () => {
    render(
      <main className="animate-fade-in">
        <TutorSheet id="tutor-sheet-id" labelledBy="tutor-heading" onClose={vi.fn()}>
          <h2 id="tutor-heading">Tutor</h2>
        </TutorSheet>
      </main>,
    )

    const sheet = screen.getByRole('dialog', { name: 'Tutor' })
    expect(sheet.parentElement).toBe(document.body)
    expect(sheet).toHaveAttribute('data-testid', 'tutor-sheet')
    expect(sheet).toHaveAttribute('id', 'tutor-sheet-id')
  })
})
