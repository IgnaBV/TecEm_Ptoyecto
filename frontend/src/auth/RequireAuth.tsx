import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { useAuth } from '../hooks/useAuth.ts'
import { loginPathFor } from './nextPath.ts'

/** Protege una ruta: sin sesión redirige a /acceso?next=… (solo rutas internas). */
export function RequireAuth({ children }: { children: ReactNode }) {
  const auth = useAuth()
  const location = useLocation()

  if (auth.status === 'loading') {
    return (
      <p role="status" className="font-mono text-sm text-fg-muted">
        Comprobando tu sesión…
      </p>
    )
  }

  if (auth.status === 'error') {
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p className="text-sm text-danger">{auth.error}</p>
        <Button variant="secondary" onClick={auth.retry} className="px-3 py-2">
          Reintentar
        </Button>
      </div>
    )
  }

  if (auth.status === 'guest') {
    return <Navigate to={loginPathFor(`${location.pathname}${location.search}`)} replace />
  }

  return <>{children}</>
}
