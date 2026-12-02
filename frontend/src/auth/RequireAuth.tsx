import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { LoadingScreen } from '../components/ui/LoadingScreen.tsx'
import { useAuth } from '../hooks/useAuth.ts'
import { loginPathFor } from './nextPath.ts'

/** Protege una ruta: sin sesión redirige a /acceso?next=… (solo rutas internas). */
export function RequireAuth({ children }: { children: ReactNode }) {
  const auth = useAuth()
  const location = useLocation()

  if (auth.status === 'loading') {
    return <LoadingScreen label="Comprobando tu sesión…" />
  }

  if (auth.status === 'error') {
    return (
      <div role="alert" className="glass flex flex-col items-start gap-3 rounded-window border border-danger/40 p-4">
        <p className="text-sm text-danger">{auth.error}</p>
        <Button variant="secondary" size="sm" onClick={auth.retry}>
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
