import { X } from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

interface LabDialogProps {
  open: boolean
  title: string
  /** Nombre del "proceso" en la barra de título. */
  process: string
  onClose: () => void
  children: ReactNode
  footer?: ReactNode
  /** Texto que describe el diálogo (aria-describedby). */
  describedBy?: string
  className?: string
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * Diálogo modal accesible con aspecto de ventana: role="dialog", aria-modal,
 * foco atrapado, Escape para cerrar y devolución del foco al cerrar.
 */
export function LabDialog({
  open,
  title,
  process,
  onClose,
  children,
  footer,
  describedBy,
  className = '',
}: LabDialogProps) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement | null>(null)
  const closeRef = useRef<HTMLButtonElement | null>(null)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!open) return undefined
    const previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null
    // Recibe el foco el elemento marcado con data-autofocus o, si no hay, el botón de cerrar.
    const preferred = panelRef.current?.querySelector<HTMLElement>('[data-autofocus]')
    ;(preferred ?? closeRef.current)?.focus()

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current()
        return
      }
      if (event.key !== 'Tab' || !panelRef.current) return
      const focusable = Array.from(panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE))
      const first = focusable[0]
      const last = focusable.at(-1)
      if (!first || !last) return
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)
    const panel = panelRef.current
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      // Devuelve el foco solo si se perdió con el diálogo: si al cerrar se
      // enfocó otra cosa a propósito (p. ej. la terminal), se respeta.
      const active = document.activeElement
      if (!active || active === document.body || panel?.contains(active)) previouslyFocused?.focus()
    }
  }, [open])

  if (!open) return null

  // Portal a <body>: el contenido de la página vive en un contexto de apilamiento (animación de
  // entrada) por debajo de la barra lateral, que si no taparía parte del diálogo.
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-6">
      <div aria-hidden="true" className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={describedBy}
        className={`relative flex max-h-[85dvh] w-full flex-col overflow-hidden rounded-t-window border border-line bg-surface-raised shadow-lg shadow-black/40 sm:rounded-window ${className}`}
      >
        <div className="flex h-9 shrink-0 items-center justify-between gap-3 border-b border-line px-3">
          <span className="truncate font-mono text-xs text-fg-muted">{process}</span>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            className="flex size-6 items-center justify-center rounded-sm bg-accent text-on-accent hover:bg-accent/85"
          >
            <X aria-hidden="true" className="size-3.5" />
          </button>
        </div>
        <div className="min-h-0 overflow-y-auto p-5">
          <h2 id={titleId} className="text-lg font-semibold text-fg">
            {title}
          </h2>
          {children}
        </div>
        {footer ? (
          <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>
        ) : null}
      </div>
    </div>,
    document.body,
  )
}
