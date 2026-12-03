import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { authResponse, mockApi, userPublic } from '../test/authFixtures.ts'
import { classAnalytics, classDetail, classRanking } from '../test/classroomFixtures.ts'
import { healthyResponse, jsonResponse } from '../test/fixtures.ts'
import { renderRoute } from '../test/renderRoute.tsx'
import type { ChallengeSpecInput } from '../types/classroom.ts'

const detail = (overrides: Record<string, unknown> = {}) => ({
  id: 'ch-9', class_id: 'cls-1', status: 'draft', version: 1, published_version: null, role: 'teacher',
  title: 'Organiza los archivos de la empresa', description: '', instructions: '', learning_goals: '',
  difficulty: 4, base_points: 500, commands: [], tutor: 'conceptual', autonomy_bonus_pct: 20, hints_total: 2,
  objectives: [], availability: 'open', opens_at: null, due_at: null, max_attempts: null, time_limit_minutes: null,
  spec: null, versions: [], ...overrides,
})

describe('Constructor de retos (Fase 8.2)', () => {
  it('carga el ejemplo, lo guarda y lo publica', async () => {
    const created: { spec: ChallengeSpecInput }[] = []
    const published: string[] = []
    mockApi({
      'GET /health': () => jsonResponse(healthyResponse),
      'GET /auth/me': () => jsonResponse(authResponse(userPublic({ role: 'TEACHER' }))),
      'GET /classes/meta': () =>
        jsonResponse({
          condition_kinds: ['path_exists', 'path_absent', 'file_content_equals', 'cwd_is', 'command_succeeded', 'visited'],
          commands: ['cd', 'cp', 'ls', 'mkdir', 'mv', 'rm'],
          tutor_modes: ['full', 'conceptual', 'off'],
          limits: { fs_entries: 60, objectives: 15, conditions: 6, hints: 5, min_points: 10, max_points: 1000 },
          home: '/home/estudiante',
        }),
      'POST /classes/cls-1/challenges': (req) => {
        created.push(req.body as { spec: ChallengeSpecInput })
        return jsonResponse(detail(), 201)
      },
      'GET /classes/cls-1/challenges/ch-9': () => jsonResponse(detail({ spec: created[0]?.spec ?? null })),
      'POST /classes/cls-1/challenges/ch-9/publish': (req) => {
        published.push(req.path)
        return jsonResponse(detail({ status: 'published', published_version: 1 }))
      },
      'GET /classes/cls-1': () => jsonResponse(classDetail({ role: 'teacher', invite_code: 'K7Q2M9XA' })),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
      'GET /classes/cls-1/analytics': () => jsonResponse(classAnalytics()),
    })
    const router = renderRoute('/clases/cls-1/retos/nuevo')
    expect(await screen.findByRole('heading', { level: 1, name: 'Nuevo reto' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Cargar ejemplo' }))
    expect(screen.getByLabelText('Título')).toHaveValue('Organiza los archivos de la empresa')
    expect(screen.getByLabelText('Árbol del entorno inicial')).toHaveTextContent('informe.txt')

    await userEvent.click(screen.getByRole('button', { name: 'Publicar' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/clases/cls-1'))
    expect(published).toHaveLength(1)
    const spec = created[0]?.spec
    expect(spec?.objectives).toHaveLength(4)
    expect(spec?.base_points).toBe(500)
    expect(spec?.assistance).toEqual({ tutor: 'conceptual', autonomy_bonus_pct: 20 })
    expect(spec?.initial_fs[2]).toEqual({ path: 'empresa/temporal.tmp', type: 'file', content: '' })
  })

  it('muestra el mensaje de validación del backend', async () => {
    mockApi({
      'GET /health': () => jsonResponse(healthyResponse),
      'GET /auth/me': () => jsonResponse(authResponse(userPublic({ role: 'TEACHER' }))),
      'POST /classes/cls-1/challenges': () =>
        jsonResponse({ detail: { code: 'invalid_challenge', message: 'El objetivo 1 necesita al menos una condición.' } }, 422),
    })
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.type(await screen.findByLabelText('Título'), 'Reto roto')
    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    expect(await screen.findByText('El objetivo 1 necesita al menos una condición.')).toBeInTheDocument()
  })
})
