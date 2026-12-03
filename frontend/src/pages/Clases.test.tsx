import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { authResponse, mockApi, userPublic, type FakeRequest } from '../test/authFixtures.ts'
import {
  challengeAttempt,
  challengeCard,
  classAnalytics,
  classDetail,
  classList,
  classRanking,
  teacherStatus,
} from '../test/classroomFixtures.ts'
import { healthyResponse, jsonResponse } from '../test/fixtures.ts'
import { renderRoute } from '../test/renderRoute.tsx'

const base = (role: 'STUDENT' | 'TEACHER' | 'ADMIN' = 'STUDENT') => ({
  'GET /health': () => jsonResponse(healthyResponse),
  'GET /auth/me': () => jsonResponse(authResponse(userPublic({ role }))),
})

describe('Clases (Fase 8.1)', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('el estudiante ve sus clases, se une con un código y llega a la clase', async () => {
    const joins: unknown[] = []
    mockApi({
      ...base(),
      'GET /classes': () => jsonResponse(classList()),
      'GET /teachers/me': () => jsonResponse(teacherStatus()),
      'POST /classes/join': (req: FakeRequest) => {
        joins.push(req.body)
        return jsonResponse(classDetail())
      },
      'GET /classes/cls-1': () => jsonResponse(classDetail()),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
    })
    const router = renderRoute('/clases')
    expect(await screen.findByRole('heading', { level: 1, name: 'Clases' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Linux 101' })).toBeInTheDocument()
    // Un estudiante no puede crear clases: ve la opción de solicitar cuenta docente.
    expect(screen.queryByRole('heading', { name: 'Crear una clase' })).toBeNull()
    expect(screen.getByRole('heading', { name: '¿Eres docente?' })).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Código de invitación'), 'k7q2m9xa')
    await userEvent.click(screen.getByRole('button', { name: 'Unirme' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/clases/cls-1'))
    expect(joins).toEqual([{ code: 'K7Q2M9XA' }])
    expect(await screen.findByRole('heading', { level: 1, name: 'Linux 101' })).toBeInTheDocument()
  })

  it('muestra el error del backend si el código no es válido', async () => {
    mockApi({
      ...base(),
      'GET /classes': () => jsonResponse(classList({ items: [] })),
      'GET /teachers/me': () => jsonResponse(teacherStatus()),
      'POST /classes/join': () =>
        jsonResponse({ detail: { code: 'invalid_invite', message: 'El código no es válido.' } }, 404),
    })
    renderRoute('/clases')
    await userEvent.type(await screen.findByLabelText('Código de invitación'), 'ZZZZZZZZ')
    await userEvent.click(screen.getByRole('button', { name: 'Unirme' }))
    expect(await screen.findByText('El código no es válido.')).toBeInTheDocument()
    expect(screen.getByText(/Todavía no estás en ninguna clase/)).toBeInTheDocument()
  })

  it('solicitar cuenta docente deja la solicitud pendiente', async () => {
    mockApi({
      ...base(),
      'GET /classes': () => jsonResponse(classList({ items: [] })),
      'GET /teachers/me': () => jsonResponse(teacherStatus()),
      'POST /teachers/request': () =>
        jsonResponse(
          teacherStatus({
            request: {
              id: 1, status: 'pending', message: '', created_at: '2026-12-01T10:00:00Z', decided_at: null,
              username: null, display_name: null,
            },
          }),
          201,
        ),
    })
    renderRoute('/clases')
    await userEvent.click(await screen.findByRole('button', { name: 'Solicitar cuenta docente' }))
    expect(await screen.findByText('Solicitud enviada')).toBeInTheDocument()
  })

  it('el administrador aprueba solicitudes docentes', async () => {
    const decided: string[] = []
    mockApi({
      ...base('ADMIN'),
      'GET /classes': () => jsonResponse(classList({ is_teacher: true, items: [] })),
      'GET /teachers/me': () => jsonResponse(teacherStatus({ role: 'ADMIN', is_teacher: true })),
      'GET /admin/teacher-requests': () =>
        jsonResponse({
          items: [
            {
              id: 5, status: 'pending', message: 'Doy clases', created_at: '2026-12-01T10:00:00Z', decided_at: null,
              username: 'profe', display_name: 'Profe Nuevo',
            },
          ],
        }),
      'POST /admin/teacher-requests/5/approve': (req) => {
        decided.push(req.path)
        return jsonResponse({
          id: 5, status: 'approved', message: 'Doy clases', created_at: '2026-12-01T10:00:00Z',
          decided_at: '2026-12-01T11:00:00Z', username: 'profe', display_name: 'Profe Nuevo',
        })
      },
    })
    renderRoute('/clases')
    expect(await screen.findByText('Profe Nuevo')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Crear una clase' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Aprobar' }))
    expect(await screen.findByText('No hay solicitudes pendientes.')).toBeInTheDocument()
    expect(decided).toHaveLength(1)
  })
})

describe('Clase: vista del estudiante', () => {
  it('muestra puntos de clase, retos y ranking, y empezar un reto abre el intento', async () => {
    mockApi({
      ...base(),
      'GET /classes/cls-1': () => jsonResponse(classDetail()),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
      'POST /classes/cls-1/challenges/ch-1/start': () => jsonResponse(challengeAttempt(), 201),
      'GET /challenge-attempts/att-1': () => jsonResponse(challengeAttempt()),
    })
    const router = renderRoute('/clases/cls-1')
    expect(await screen.findByRole('heading', { level: 1, name: 'Linux 101' })).toBeInTheDocument()
    expect(screen.getByText(/independientes de tu XP global/)).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Ranking de la clase' })
    expect(table.querySelector('tr[aria-current="true"]')).toHaveTextContent('Ana López')
    expect(table).not.toHaveTextContent('@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Empezar' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/clases/cls-1/intentos/att-1'))
  })

  it('un reto cerrado o sin intentos no se puede empezar', async () => {
    mockApi({
      ...base(),
      'GET /classes/cls-1': () =>
        jsonResponse(
          classDetail({
            challenges: [
              challengeCard({ id: 'a', title: 'Cerrado', availability: 'closed' }),
              challengeCard({ id: 'b', title: 'Agotado', my_state: 'failed', max_attempts: 1, attempts_used: 1 }),
            ],
          }),
        ),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
    })
    renderRoute('/clases/cls-1')
    await screen.findByRole('heading', { name: 'Cerrado' })
    for (const button of screen.getAllByRole('button', { name: 'Empezar' })) expect(button).toBeDisabled()
    expect(screen.getByText('Sin intentos')).toBeInTheDocument()
  })
})

describe('Clase: panel del docente', () => {
  const teacherDetail = () =>
    classDetail({
      role: 'teacher',
      invite_code: 'K7Q2M9XA',
      invite_enabled: true,
      my_points: null,
      my_position: null,
      challenges: [
        challengeCard({ my_state: null, has_unpublished_changes: false }),
        challengeCard({ id: 'ch-2', title: 'Borrador', status: 'draft', published_version: null, my_state: null, has_unpublished_changes: true }),
      ],
    })

  it('muestra el código, las pestañas y la analítica', async () => {
    mockApi({
      ...base('TEACHER'),
      'GET /classes/cls-1': () => jsonResponse(teacherDetail()),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
      'GET /classes/cls-1/analytics': () => jsonResponse(classAnalytics()),
    })
    renderRoute('/clases/cls-1')
    expect(await screen.findByText('K7Q2M9XA')).toBeInTheDocument()
    const tabs = screen.getByRole('tablist', { name: 'Secciones de la clase' })
    expect(within(tabs).getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'Resumen', 'Estudiantes', 'Retos', 'Ranking', 'Analítica', 'Configuración',
    ])

    await userEvent.click(within(tabs).getByRole('tab', { name: 'Retos' }))
    expect(screen.getByRole('heading', { name: 'Borrador' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publicar v1' })).toBeInTheDocument()

    await userEvent.click(within(tabs).getByRole('tab', { name: 'Analítica' }))
    expect(screen.getByText('Estudiantes que podrían necesitar apoyo')).toBeInTheDocument()
    expect(screen.getByText('Mueve el informe (sin lograr en 1)')).toBeInTheDocument()

    await userEvent.click(within(tabs).getByRole('tab', { name: 'Estudiantes' }))
    expect(screen.getByText('Podría necesitar apoyo')).toBeInTheDocument()
  })

  it('activar la bonificación adaptativa guarda la configuración', async () => {
    const patches: unknown[] = []
    mockApi({
      ...base('TEACHER'),
      'GET /classes/cls-1': () => jsonResponse(teacherDetail()),
      'GET /classes/cls-1/ranking': () => jsonResponse(classRanking()),
      'GET /classes/cls-1/analytics': () => jsonResponse(classAnalytics()),
      'PATCH /classes/cls-1': (req) => {
        patches.push(req.body)
        return jsonResponse({ ...teacherDetail(), adaptive_enabled: true })
      },
    })
    renderRoute('/clases/cls-1')
    await userEvent.click(await screen.findByRole('tab', { name: 'Configuración' }))
    const toggle = screen.getByRole('checkbox', { name: /Bonificación adaptativa/ })
    await userEvent.click(toggle)
    await waitFor(() => expect(toggle).toBeChecked())
    expect(patches).toEqual([{ adaptive_enabled: true }])
  })
})
