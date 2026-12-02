import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import { csrfStore } from '../services/apiClient.ts'

// xterm necesita canvas/medidas reales: en jsdom se sustituye por dobles.
vi.mock('@xterm/xterm', async () => {
  const { FakeTerminal } = await import('./xtermMock.ts')
  return { Terminal: FakeTerminal }
})
vi.mock('@xterm/addon-fit', async () => {
  const { FakeFitAddon } = await import('./xtermMock.ts')
  return { FitAddon: FakeFitAddon }
})

// jsdom no implementa ResizeObserver ni matchMedia.
if (typeof globalThis.ResizeObserver === 'undefined') {
  class ResizeObserverStub {
    observe(): void {}
    unobserve(): void {}
    disconnect(): void {}
  }
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
}

if (typeof window.matchMedia !== 'function') {
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
  window.localStorage.clear()
  csrfStore.clear()
})
