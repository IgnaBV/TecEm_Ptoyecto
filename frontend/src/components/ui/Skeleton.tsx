import type { ReactNode } from 'react'

interface SkeletonProps {
  className?: string
}

/** Bloque de carga con brillo. Decorativo: el estado lo anuncia `SkeletonRegion`. */
export function Skeleton({ className = 'h-4 w-full' }: SkeletonProps) {
  return <span aria-hidden="true" className={`skeleton block rounded-md ${className}`} />
}

/** Varias líneas de texto simuladas (la última más corta). */
export function SkeletonText({ lines = 3, className = '' }: { lines?: number; className?: string }) {
  return (
    <span aria-hidden="true" className={`flex flex-col gap-2 ${className}`}>
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} className={`h-3 ${index === lines - 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </span>
  )
}

/** Tarjeta-ventana simulada mientras carga una sección. */
export function SkeletonWindow({ className = '', lines = 4 }: { className?: string; lines?: number }) {
  return (
    <div aria-hidden="true" className={`glass overflow-hidden rounded-window border ${className}`}>
      <div className="glass-strong flex h-9 items-center border-b px-3">
        <Skeleton className="h-3 w-24" />
      </div>
      <div className="flex flex-col gap-4 p-5 sm:p-6">
        <Skeleton className="h-6 w-1/2" />
        <SkeletonText lines={lines} />
      </div>
    </div>
  )
}

interface SkeletonRegionProps {
  /** Texto que anuncian los lectores de pantalla (p. ej. "Cargando tu progreso…"). */
  label: string
  children: ReactNode
  className?: string
}

/** Contenedor accesible de esqueletos: `role="status"` con el texto oculto visualmente. */
export function SkeletonRegion({ label, children, className = '' }: SkeletonRegionProps) {
  return (
    <div role="status" aria-live="polite" className={className}>
      <span className="sr-only">{label}</span>
      {children}
    </div>
  )
}
