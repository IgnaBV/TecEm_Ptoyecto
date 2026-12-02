import { useId, type ReactNode } from 'react'

interface AppWindowProps {
  /** Nombre del "proceso" que aparece en la barra de título (p. ej. `health.exe`). */
  title: string
  children: ReactNode
  /** Elemento semántico contenedor. Por defecto `section`. */
  as?: 'section' | 'article' | 'div'
  /**
   * Id del encabezado real que da nombre a la ventana. Si no se indica,
   * la ventana se etiqueta con el nombre de la barra de título.
   */
  labelledBy?: string
  /** Contenido extra a la izquierda de los controles (p. ej. un indicador). */
  titleExtra?: ReactNode
  className?: string
  bodyClassName?: string
  /** Brillo de acento y ligera elevación al pasar el ratón (tarjetas interactivas). */
  interactive?: boolean
}

/**
 * Ventana de "aplicación de escritorio": barra de título con nombre en mono
 * y controles decorativos `_ □ ×` (no interactivos, ocultos a lectores de pantalla).
 * Fase 10: superficie de vidrio (translúcida con desenfoque) y entrada animada.
 */
export function AppWindow({
  title,
  children,
  as: Tag = 'section',
  labelledBy,
  titleExtra,
  className = '',
  bodyClassName = 'p-5 sm:p-6',
  interactive = false,
}: AppWindowProps) {
  const titleId = useId()
  return (
    <Tag
      aria-labelledby={labelledBy ?? titleId}
      className={`glass animate-fade-up overflow-hidden rounded-window border shadow-xl shadow-black/30 transition-[box-shadow,border-color,translate] duration-300 ${
        interactive ? 'hover:-translate-y-0.5 hover:border-accent/40 hover:glow-accent' : ''
      } ${className}`}
    >
      <div className="glass-strong flex h-9 items-center justify-between gap-3 border-b px-3">
        <span id={titleId} className="truncate font-mono text-xs text-fg-muted">
          {title}
        </span>
        <div className="flex shrink-0 items-center gap-3">
          {titleExtra}
          <span aria-hidden="true" className="flex items-center gap-1 font-mono text-xs leading-none select-none">
            <span className="flex size-5 items-center justify-center rounded-sm text-fg-muted">_</span>
            <span className="flex size-5 items-center justify-center rounded-sm text-fg-muted">□</span>
            <span className="flex size-5 items-center justify-center rounded-sm bg-accent text-on-accent">×</span>
          </span>
        </div>
      </div>
      <div className={bodyClassName}>{children}</div>
    </Tag>
  )
}
