import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

interface TutorSheetProps {
  id: string
  labelledBy: string
  onClose: () => void
  /** Mientras otro diálogo está encima, esta hoja no atiende el teclado. */
  suspended?: boolean
  children: ReactNode
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * Hoja a pantalla completa para el tutor en pantallas pequeñas: role="dialog",
 * foco atrapado y Escape para cerrar. Al cerrarla se vuelve a la terminal.
 */
export function TutorSheet({ id, labelledBy, onClose, suspended = false, children }: TutorSheetProps) {
  const panelRef = useRef<HTMLDivElement | null>(null)
  const onCloseRef = useRef(onClose)
  const suspendedRef = useRef(suspended)

  useEffect(() => {
    onCloseRef.current = onClose
    suspendedRef.current = suspended
  }, [onClose, suspended])

  useEffect(() => {
    const panel = panelRef.current
    const previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null
    panel?.querySelector<HTMLInputElement>('input[type="text"]')?.focus()

    const onKeyDown = (event: KeyboardEvent) => {
      if (suspendedRef.current || !panel) return
      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE))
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
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      const active = document.activeElement
      if (!active || active === document.body || panel?.contains(active)) previouslyFocused?.focus()
    }
  }, [])

  // Se monta en document.body: el <main> de MainLayout tiene animate-fade-in (transform),
  // lo que crea un contexto de apilamiento y dejaría la hoja por debajo del sidebar (z-40).
  return createPortal(
    <div
      ref={panelRef}
      id={id}
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelledBy}
      data-testid="tutor-sheet"
      className="fixed inset-0 z-50 flex flex-col bg-surface"
    >
      {children}
    </div>,
    document.body,
  )
}
