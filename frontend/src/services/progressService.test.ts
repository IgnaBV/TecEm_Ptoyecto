import { describe, expect, it } from 'vitest'
import { jsonResponse, mockFetch } from '../test/fixtures.ts'
import { API } from '../test/labFixtures.ts'
import { achievement, historyItem, progressOverview, ZERO_PERFORMANCE } from '../test/missionFixtures.ts'
import { ApiError } from './apiClient.ts'
import { getAchievements, getHistory, getPerformance, getProgress, getXp } from './progressService.ts'

function lastUrl(fetchMock: ReturnType<typeof mockFetch>): string {
  return String(fetchMock.mock.calls.at(-1)?.[0])
}

const FEATURE_REPORT = {
  ready: false,
  reason: 'insufficient_history',
  model_version: '2.0.0',
  features: { missions_completed: null },
  compatibility: { missions_completed: 'compatible' },
  computed_at: '2026-12-01T12:00:00Z',
  history_window_end: null,
}

describe('progressService', () => {
  it('getProgress llama a GET /progress/me y valida el resumen', async () => {
    const fetchMock = mockFetch(async () => jsonResponse(progressOverview()))
    const data = await getProgress()
    expect(lastUrl(fetchMock)).toBe(`${API}/progress/me`)
    expect(data.level.title).toBe('Explorador')
    expect(data.performance.command_success_rate).toBeNull()
  })

  it('getHistory pasa limit y offset en la query', async () => {
    const fetchMock = mockFetch(async () => jsonResponse({ total: 1, items: [historyItem()] }))
    const page = await getHistory({ limit: 20, offset: 40 })
    expect(lastUrl(fetchMock)).toBe(`${API}/progress/me/history?limit=20&offset=40`)
    expect(page.items[0]?.mission_title).toBe('Primera terminal')
  })

  it('getAchievements devuelve los logros con su estado', async () => {
    mockFetch(async () => jsonResponse({ items: [achievement({ earned: true, earned_at: '2026-12-01T10:00:00Z' })] }))
    const data = await getAchievements()
    expect(data.items[0]).toMatchObject({ id: 'primer-paso', earned: true })
  })

  it('getXp y getPerformance usan sus rutas', async () => {
    const xpMock = mockFetch(async () => jsonResponse({ xp_total: 0, total: 0, items: [] }))
    await getXp({ limit: 5, offset: 0 })
    expect(lastUrl(xpMock)).toBe(`${API}/progress/me/xp?limit=5&offset=0`)

    const perfMock = mockFetch(async () => jsonResponse({ summary: ZERO_PERFORMANCE, adaptive_features: FEATURE_REPORT }))
    const data = await getPerformance()
    expect(lastUrl(perfMock)).toBe(`${API}/progress/me/performance`)
    expect(data.adaptive_features.ready).toBe(false)
  })

  it('rechaza una respuesta de progreso que no cumple el contrato', async () => {
    mockFetch(async () => jsonResponse({ xp_total: 'mucho' }))
    await expect(getProgress()).rejects.toMatchObject({ kind: 'parse' })
    await expect(getProgress()).rejects.toBeInstanceOf(ApiError)
  })
})
