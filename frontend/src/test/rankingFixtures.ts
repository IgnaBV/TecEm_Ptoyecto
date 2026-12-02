import type { AdaptiveBonus, AdaptiveOverview, RankingEntry, RankingResponse } from '../types/ranking.ts'

export function rankingEntry(overrides: Partial<RankingEntry> = {}): RankingEntry {
  return {
    position: 1,
    username: 'ana',
    display_name: 'Ana López',
    xp_total: 500,
    level: 3,
    level_title: 'Exploradora',
    missions_completed: 5,
    achievements: 2,
    is_me: false,
    ...overrides,
  }
}

export function rankingResponse(overrides: Partial<RankingResponse> = {}): RankingResponse {
  const items = [
    rankingEntry({ position: 1, username: 'ana', display_name: 'Ana López', xp_total: 500 }),
    rankingEntry({ position: 2, username: 'beto', display_name: 'Beto Ruiz', xp_total: 300, is_me: true }),
    rankingEntry({ position: 3, username: 'carla', display_name: 'Carla Paz', xp_total: 100 }),
  ]
  return {
    total: items.length,
    items,
    me: { ...items[1]!, standing: 0.5, xp_to_next_position: 200 },
    generated_at: '2026-12-01T12:00:00Z',
    ...overrides,
  }
}

export function adaptiveBonus(overrides: Partial<AdaptiveBonus> = {}): AdaptiveBonus {
  return {
    status: 'applied',
    bonus_xp: 25,
    predicted_attempts: 3,
    source: 'model',
    difficulty_pct: 0.125,
    catch_up_pct: 0.1,
    performance_pct: 0.05,
    total_pct: 0.25,
    ranking_position: 2,
    ranking_total: 3,
    model_version: '2.0.0',
    policy_version: '1.0',
    ...overrides,
  }
}

export function adaptiveOverview(overrides: Partial<AdaptiveOverview> = {}): AdaptiveOverview {
  return {
    model_available: true,
    model_version: '2.0.0',
    policy_version: '1.0',
    ranking: { position: 2, total: 3, standing: 0.5 },
    next_mission: { id: 'm03', title: 'Constructor', difficulty: 2, xp_reward: 100 },
    preview: adaptiveBonus({ performance_pct: 0, total_pct: 0.2, bonus_xp: 20 }),
    total_bonus_xp: 25,
    history: [
      { mission_id: 'm02', mission_title: 'Explorador', base_xp: 100, bonus: adaptiveBonus(), created_at: '2026-12-01T10:00:00Z' },
    ],
    ...overrides,
  }
}
