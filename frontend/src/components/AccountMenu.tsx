import { ChevronDown, LogIn, LogOut, UserRound } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ROUTES } from '../config/navigation.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { Button } from './ui/Button.tsx'

/**
 * Menú de cuenta de la cabecera. Sin sesión, un botón para iniciar sesión.
 * Con sesión, el nombre visible con "Perfil" y "Cerrar sesión". Se cierra con Escape y al pulsar fuera.
 */
export function AccountMenu() {
  const auth = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement | null>(null)
  const triggerRef = useRef<HTMLButtonElement | null>(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return undefined
    const onPointerDown = (event: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      triggerRef.current?.focus()
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  const user = auth.user
  if (auth.status !== 'authenticated' || user === null) {
    return (
      <Button to={ROUTES.acceso} variant="secondary" className="px-3 py-2">
        <LogIn aria-hidden="true" className="size-4" />
        Iniciar sesión
      </Button>
    )
  }

  const onLogout = () => {
    setOpen(false)
    // Se sale de la página protegida antes de cerrar la sesión para no volver a /acceso.
    navigate(ROUTES.home, { replace: true })
    void auth.logout()
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={`Cuenta de ${user.display_name}`}
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-2 rounded-md border border-line px-2.5 py-1.5 text-sm text-fg hover:border-accent/60 hover:bg-accent-soft"
      >
        <UserRound aria-hidden="true" className="size-4 text-accent" />
        <span className="hidden max-w-32 truncate sm:inline">{user.display_name}</span>
        <ChevronDown aria-hidden="true" className="size-4 text-fg-muted" />
      </button>
      {open ? (
        <div
          id={menuId}
          className="absolute right-0 top-full z-30 mt-2 flex w-56 flex-col gap-0.5 rounded-md border border-line bg-surface-raised p-1 shadow-lg shadow-black/30"
        >
          <p className="truncate px-3 py-2 text-xs text-fg-muted">{user.email}</p>
          <Link
            to={ROUTES.perfil}
            onClick={() => setOpen(false)}
            className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-fg hover:bg-surface-overlay"
          >
            <UserRound aria-hidden="true" className="size-4" />
            Perfil
          </Link>
          <button
            type="button"
            onClick={onLogout}
            className="flex items-center gap-2 rounded-md px-3 py-2 text-left text-sm text-fg hover:bg-surface-overlay"
          >
            <LogOut aria-hidden="true" className="size-4" />
            Cerrar sesión
          </button>
        </div>
      ) : null}
    </div>
  )
}
