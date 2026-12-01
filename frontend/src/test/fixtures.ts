import { vi } from 'vitest'
import type { HealthResponse } from '../types/health.ts'

export const healthyResponse: HealthResponse = {
  status: 'ok',
  app: 'RootQuest',
  version: '0.1.0',
  environment: 'development',
  database: { status: 'ok', engine: 'sqlite' },
  timestamp: '2026-12-01T12:00:00Z',
}

export const degradedResponse: HealthResponse = {
  ...healthyResponse,
  status: 'degraded',
  database: { status: 'error', engine: 'sqlite' },
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** Sustituye fetch global por un mock y lo devuelve. */
export function mockFetch(impl: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  const fn = vi.fn(impl)
  vi.stubGlobal('fetch', fn)
  return fn
}
