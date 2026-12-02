import { LogoMark } from '../BrandLogo.tsx'

interface LoadingScreenProps {
  /** Mensaje para lectores de pantalla y bajo el logo. */
  label?: string
  /** `page` ocupa el área de contenido; `fullscreen` toda la ventana (arranque). */
  variant?: 'page' | 'fullscreen'
}

/**
 * Pantalla de carga con el logo girando en 3D, un anillo orbital y una barra
 * indeterminada. Se usa al descargar páginas diferidas y al comprobar la sesión.
 */
export function LoadingScreen({ label = 'Cargando…', variant = 'page' }: LoadingScreenProps) {
  const frame =
    variant === 'fullscreen'
      ? 'fixed inset-0 z-50 bg-surface/95 backdrop-blur-md'
      : 'min-h-[50vh] w-full'
  return (
    <div role="status" aria-live="polite" className={`animate-fade-in flex flex-col items-center justify-center gap-6 ${frame}`}>
      <div className="perspective-1000 relative flex size-28 items-center justify-center">
        <span
          aria-hidden="true"
          className="absolute inset-0 rounded-full border border-accent/25 border-t-accent animate-spin"
        />
        <span aria-hidden="true" className="absolute inset-3 rounded-full border border-dashed border-line animate-spin-slow" />
        <span aria-hidden="true" className="absolute size-2 rounded-full bg-accent [--orbit-radius:3.4rem] animate-orbit" />
        <span className="preserve-3d animate-float">
          <LogoMark animated className="size-14 drop-shadow-[0_8px_24px_rgb(204_148_123/0.55)]" />
        </span>
      </div>
      <div className="flex w-48 flex-col items-center gap-2">
        <p className="font-mono text-xs text-fg-muted">{label}</p>
        <span aria-hidden="true" className="relative h-1 w-full overflow-hidden rounded-full bg-surface-overlay">
          <span className="skeleton absolute inset-0 rounded-full bg-accent/40" />
        </span>
      </div>
    </div>
  )
}
