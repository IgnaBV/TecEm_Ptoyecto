import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { authResponse, mockApi, userPublic } from '../test/authFixtures.ts'
import { classAnalytics, classDetail, classRanking } from '../test/classroomFixtures.ts'
import { healthyResponse, jsonResponse } from '../test/fixtures.ts'
import { renderRoute } from '../test/renderRoute.tsx'
import type { ChallengeSpecInput, GeneratedChallenge } from '../types/classroom.ts'

const builderMeta = () => ({
  condition_kinds: ['path_exists', 'path_absent', 'file_content_equals', 'cwd_is', 'command_succeeded', 'visited'],
  commands: ['cd', 'cp', 'ls', 'mkdir', 'mv', 'rm'],
  tutor_modes: ['full', 'conceptual', 'off'],
  limits: { fs_entries: 60, objectives: 15, conditions: 6, hints: 5, min_points: 10, max_points: 1000 },
  home: '/home/estudiante',
  generator_themes: [
    { id: 'oficina', label: 'Oficina', description: 'Archivos de una empresa por departamentos.' },
    { id: 'respaldo', label: 'Respaldo', description: 'Copias de seguridad y limpieza.' },
  ],
  generator_lengths: [
    { id: 'short', label: 'Corto', objectives: '4–5' },
    { id: 'medium', label: 'Medio', objectives: '7–9' },
    { id: 'long', label: 'Largo', objectives: '11–14' },
  ],
})

const generated = (overrides: Partial<GeneratedChallenge> = {}): GeneratedChallenge => ({
  spec: {
    title: 'Reto generado de prueba',
    description: 'Ordena la carpeta.',
    instructions: 'Crea la estructura pedida.',
    learning_goals: 'Practicar mkdir.',
    difficulty: 3,
    base_points: 120,
    commands: ['mkdir'],
    initial_fs: [{ path: '/home/estudiante/empresa', type: 'directory' }],
    objectives: [
      {
        description: 'Crea la carpeta empresa/archivo',
        conditions: [{ kind: 'path_exists', path: '/home/estudiante/empresa/archivo', node_type: 'directory' }],
      },
    ],
    hints: [],
    assistance: { tutor: 'conceptual', autonomy_bonus_pct: 10 },
  },
  reference_solution: ['mkdir empresa/archivo'],
  seed: 4242,
  ...overrides,
})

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
        jsonResponse(builderMeta()),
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

describe('Generador automático de retos (Fase 8.4)', () => {
  function mockBuilder(generate: (body: unknown) => Response) {
    const calls: { body: unknown }[] = []
    const fetchMock = mockApi({
      'GET /health': () => jsonResponse(healthyResponse),
      'GET /auth/me': () => jsonResponse(authResponse(userPublic({ role: 'TEACHER' }))),
      'GET /classes/meta': () => jsonResponse(builderMeta()),
      'POST /classes/cls-1/challenges/generate': (req) => {
        calls.push({ body: req.body })
        return generate(req.body)
      },
      'POST /classes/cls-1/challenges': (req) => {
        created.push(req.body as { spec: ChallengeSpecInput })
        return jsonResponse(detail(), 201)
      },
    })
    const created: { spec: ChallengeSpecInput }[] = []
    return { fetchMock, calls, created }
  }

  it('genera el reto, lo carga en el constructor y no lo guarda', async () => {
    const { calls, created } = mockBuilder(() => jsonResponse(generated()))
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Generar reto automáticamente' }))
    const dialog = screen.getByRole('dialog', { name: 'Generar reto automáticamente' })
    expect(dialog).not.toHaveTextContent('Se reemplazará el contenido actual del reto')
    await userEvent.selectOptions(within(dialog).getByLabelText('Tema'), 'respaldo')
    await userEvent.selectOptions(within(dialog).getByLabelText('Duración'), 'long')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Generar' }))

    expect(await screen.findByLabelText('Título')).toHaveValue('Reto generado de prueba')
    expect(screen.getByText('Reto generado. Revísalo y ajústalo antes de guardarlo.')).toBeInTheDocument()
    expect(screen.getByLabelText('Árbol del entorno inicial')).toHaveTextContent('empresa/')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(calls[0]?.body).toEqual({ theme: 'respaldo', difficulty: 2, length: 'long', seed: null })
    expect(created).toHaveLength(0)
  })

  it('avisa de que se reemplazará el contenido solo si el constructor ya tiene contenido', async () => {
    mockBuilder(() => jsonResponse(generated()))
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Cargar ejemplo' }))
    await userEvent.click(screen.getByRole('button', { name: 'Generar reto automáticamente' }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Se reemplazará el contenido actual del reto')
  })

  it('«Otra variante» vuelve a generar con los mismos parámetros y sin semilla', async () => {
    const { calls } = mockBuilder(() => jsonResponse(generated()))
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Generar reto automáticamente' }))
    await userEvent.selectOptions(screen.getByLabelText('Tema'), 'respaldo')
    await userEvent.click(screen.getByRole('button', { name: 'Generar' }))
    await screen.findByText('Reto generado. Revísalo y ajústalo antes de guardarlo.')
    await userEvent.click(screen.getByRole('button', { name: 'Otra variante' }))
    await waitFor(() => expect(calls).toHaveLength(2))
    expect(calls[1]?.body).toEqual(calls[0]?.body)
    expect(calls[1]?.body).toMatchObject({ seed: null, theme: 'respaldo' })
  })

  it('muestra la solución de referencia y no la envía al guardar', async () => {
    const created: { body: unknown }[] = []
    mockApi({
      'GET /health': () => jsonResponse(healthyResponse),
      'GET /auth/me': () => jsonResponse(authResponse(userPublic({ role: 'TEACHER' }))),
      'GET /classes/meta': () => jsonResponse(builderMeta()),
      'POST /classes/cls-1/challenges/generate': () => jsonResponse(generated()),
      'POST /classes/cls-1/challenges': (req) => {
        created.push({ body: req.body })
        return jsonResponse(detail(), 201)
      },
    })
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Generar reto automáticamente' }))
    await userEvent.click(screen.getByRole('button', { name: 'Generar' }))
    await screen.findByText('Reto generado. Revísalo y ajústalo antes de guardarlo.')
    expect(screen.getByText('Solución de referencia (solo la ves tú)')).toBeInTheDocument()
    expect(screen.getByText('mkdir empresa/archivo').closest('ol')).toHaveClass('font-mono')

    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await waitFor(() => expect(created).toHaveLength(1))
    expect(JSON.stringify(created[0]?.body)).not.toContain('reference_solution')
    expect(JSON.stringify(created[0]?.body)).not.toContain('mkdir empresa/archivo')
  })

  it('muestra el error de la API en el diálogo', async () => {
    mockBuilder(() => jsonResponse({ detail: { code: 'invalid_challenge', message: 'Tema no válido.' } }, 422))
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Generar reto automáticamente' }))
    await userEvent.click(screen.getByRole('button', { name: 'Generar' }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('No se pudo generar el reto')
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generar' })).toBeEnabled()
  })

  it('rechaza una respuesta que no cumple el contrato', async () => {
    mockBuilder(() => jsonResponse({ spec: {}, seed: 1 }))
    renderRoute('/clases/cls-1/retos/nuevo')
    await userEvent.click(await screen.findByRole('button', { name: 'Generar reto automáticamente' }))
    await userEvent.click(screen.getByRole('button', { name: 'Generar' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.queryByLabelText('Título')).toHaveValue('')
  })
})
