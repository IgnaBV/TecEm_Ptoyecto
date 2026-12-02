import { useEffect, useState } from 'react'
import { useReducedMotion } from './useReducedMotion.ts'

/** En entornos sin animación real (jsdom de los tests) se muestra el valor final directamente. */
const NO_ANIMATION = typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent)

/**
 * Cuenta desde 0 hasta `target` con easing (contadores de los indicadores del dashboard).
 * Respeta `prefers-reduced-motion`: en ese caso devuelve el valor final sin animar.
 */
export function useCountUp(target: number, durationMs = 900): number {
  const reduced = useReducedMotion()
  const skip = reduced || NO_ANIMATION || !Number.isFinite(target)
  const [value, setValue] = useState(0)

  useEffect(() => {
    if (skip) return
    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs)
      const eased = 1 - (1 - t) ** 3
      setValue(target * eased)
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, durationMs, skip])

  return skip ? target : value
}
