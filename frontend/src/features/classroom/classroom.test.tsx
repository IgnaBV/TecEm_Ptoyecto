import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { challengeAttempt } from '../../test/classroomFixtures.ts'
import { isBuilderMeta, isGeneratedChallenge } from '../../types/classroom.ts'
import { builderHasContent, cleanSpec, emptySpec, exampleSpec, fsPreview, relativePath, specFromDetail, specFromGenerated } from './builderModel.ts'
import { ChallengePanel } from './ChallengePanel.tsx'
import { fromLocalInput, toLocalInput } from './format.ts'

describe('builderModel', () => {
  it('cleanSpec quita pistas vacías y campos que no aplican', () => {
    const spec = { ...exampleSpec(), hints: ['  una  ', ' '] }
    spec.initial_fs = [{ path: ' carpeta ', type: 'directory', content: 'ignorado' }, { path: '', type: 'file' }]
    const clean = cleanSpec(spec)
    expect(clean.hints).toEqual(['una'])
    expect(clean.initial_fs).toEqual([{ path: 'carpeta', type: 'directory' }])
    expect(clean.objectives[0]?.conditions[0]).toEqual({ kind: 'path_exists', path: 'empresa/archivo', node_type: 'directory' })
  })

  it('fsPreview dibuja el árbol con carpetas intermedias', () => {
    const lines = fsPreview({ ...exampleSpec(), initial_fs: [{ path: 'a/b/c.txt', type: 'file' }] }, '/home/estudiante')
    expect(lines).toEqual(['📁 a/', '  📁 b/', '    📄 c.txt'])
  })

  it('specFromDetail muestra las rutas relativas a la carpeta personal', () => {
    expect(relativePath('/home/estudiante/empresa/x.txt')).toBe('empresa/x.txt')
    const spec = specFromDetail({
      spec: {
        title: 'T',
        initial_fs: [{ path: '/home/estudiante/empresa', type: 'directory' }],
        objectives: [{ description: 'd', conditions: [{ kind: 'cwd_is', path: '/home/estudiante/empresa' }] }],
      },
      title: 'T',
    } as never)
    expect(spec.initial_fs[0]?.path).toBe('empresa')
    expect(spec.objectives[0]?.conditions[0]?.path).toBe('empresa')
    expect(spec.assistance.tutor).toBe('conceptual')
  })

  it('las fechas locales se convierten en ISO y vuelven', () => {
    const iso = fromLocalInput('2026-12-24T18:30')
    expect(iso).not.toBeNull()
    expect(toLocalInput(iso)).toBe('2026-12-24T18:30')
    expect(fromLocalInput('')).toBeNull()
  })
})

describe('ChallengePanel', () => {
  it('muestra objetivos, pistas y el bono de autonomía', async () => {
    const onHint = vi.fn()
    render(
      <ChallengePanel
        attempt={challengeAttempt({ hints: ['Usa mkdir.'] })}
        validating={false}
        actionError={null}
        hintPending={false}
        onRequestHint={onHint}
        onValidate={vi.fn()}
        onRequestAbandon={vi.fn()}
      />,
    )
    expect(screen.getByText('Objetivos 1/2')).toBeInTheDocument()
    expect(screen.getByText('(completado)')).toBeInTheDocument()
    expect(screen.getByText('Usa mkdir.')).toBeInTheDocument()
    expect(screen.getByText(/Bono de autonomía: \+20 %/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Pedir pista' }))
    expect(onHint).toHaveBeenCalledOnce()
  })

  it('muestra el tiempo restante y el modo vista previa', () => {
    const expires = new Date(Date.now() + 90_000).toISOString()
    render(
      <ChallengePanel
        attempt={challengeAttempt({ expires_at: expires, is_preview: true, hints_total: 0 })}
        validating
        actionError="Algo falló"
        hintPending={false}
        onRequestHint={vi.fn()}
        onValidate={vi.fn()}
        onRequestAbandon={vi.fn()}
      />,
    )
    expect(screen.getByRole('timer', { name: 'Tiempo restante' }).textContent).toMatch(/^1:(2|3)\d$/)
    expect(screen.getByText('Vista previa del docente')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Algo falló')
    expect(screen.queryByRole('button', { name: 'Pedir pista' })).toBeNull()
  })
})

describe('Generador automático (Fase 8.4)', () => {
  it('specFromGenerated convierte las rutas absolutas en relativas', () => {
    const spec = specFromGenerated({
      ...emptySpec(),
      title: 'Generado',
      initial_fs: [{ path: '/home/estudiante/empresa', type: 'directory' }],
      objectives: [{ description: 'd', conditions: [{ kind: 'cwd_is', path: '/home/estudiante/empresa' }] }],
    })
    expect(spec.initial_fs[0]?.path).toBe('empresa')
    expect(spec.objectives[0]?.conditions[0]?.path).toBe('empresa')
  })

  it('builderHasContent ignora el borrador vacío', () => {
    expect(builderHasContent(emptySpec())).toBe(false)
    expect(builderHasContent({ ...emptySpec(), title: 'Algo' })).toBe(true)
    expect(builderHasContent({ ...emptySpec(), objectives: [{ description: 'Crea x', conditions: [] }] })).toBe(true)
    expect(builderHasContent({ ...emptySpec(), initial_fs: [{ path: 'a', type: 'directory' }] })).toBe(true)
  })

  it('las guardas exigen los campos del generador', () => {
    const meta = {
      condition_kinds: [],
      commands: [],
      tutor_modes: [],
      limits: {},
      home: '/home/estudiante',
      generator_themes: [{ id: 'oficina', label: 'Oficina', description: 'Empresa.' }],
      generator_lengths: [{ id: 'short', label: 'Corto', objectives: '4–5' }],
    }
    expect(isBuilderMeta(meta)).toBe(true)
    expect(isBuilderMeta({ ...meta, generator_themes: undefined })).toBe(false)
    expect(isBuilderMeta({ ...meta, generator_lengths: [{ id: 'short' }] })).toBe(false)

    const generated = { spec: { ...emptySpec() }, reference_solution: ['pwd'], seed: 7 }
    expect(isGeneratedChallenge(generated)).toBe(true)
    expect(isGeneratedChallenge({ ...generated, reference_solution: [1] })).toBe(false)
    expect(isGeneratedChallenge({ ...generated, seed: '7' })).toBe(false)
    expect(isGeneratedChallenge({ ...generated, spec: {} })).toBe(false)
  })
})
