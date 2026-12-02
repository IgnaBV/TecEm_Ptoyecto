import { useRef, type PointerEvent, type ReactNode } from 'react'
import { useReducedMotion } from '../../hooks/useReducedMotion.ts'

interface Tilt3DProps {
  children: ReactNode
  /** Inclinación máxima en grados. */
  max?: number
  className?: string
}

/**
 * Inclina su contenido en 3D siguiendo el puntero (tarjetas del podio, hero).
 * Solo con ratón: en táctil o con `prefers-reduced-motion` queda plano.
 */
export function Tilt3D({ children, max = 10, className = '' }: Tilt3DProps) {
  const ref = useRef<HTMLDivElement>(null)
  const reduced = useReducedMotion()

  const onMove = (event: PointerEvent<HTMLDivElement>) => {
    const node = ref.current
    if (!node || reduced || event.pointerType !== 'mouse') return
    const rect = node.getBoundingClientRect()
    const x = (event.clientX - rect.left) / rect.width - 0.5
    const y = (event.clientY - rect.top) / rect.height - 0.5
    node.style.transform = `rotateX(${(-y * max).toFixed(2)}deg) rotateY(${(x * max).toFixed(2)}deg) translateZ(0)`
  }
  const reset = () => {
    if (ref.current) ref.current.style.transform = ''
  }

  return (
    <div className={`perspective-1000 ${className}`}>
      <div
        ref={ref}
        onPointerMove={onMove}
        onPointerLeave={reset}
        className="preserve-3d h-full transition-transform duration-200 ease-out will-change-transform"
      >
        {children}
      </div>
    </div>
  )
}
