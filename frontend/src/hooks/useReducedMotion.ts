import { useMediaQuery } from './useMediaQuery.ts'

/** `true` si el usuario pidió reducir el movimiento (se desactivan 3D y contadores). */
export function useReducedMotion(): boolean {
  return useMediaQuery('(prefers-reduced-motion: reduce)')
}
