import { Outlet, Link } from 'react-router'
import { BrandLogo } from '../components/BrandLogo.tsx'
import { ROUTES } from '../config/navigation.ts'

/** Cáscara de las páginas de cuenta: sin barra lateral, con la marca y el contenido centrado. */
export function AuthLayout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-16 items-center border-b border-line bg-surface/90 px-4 sm:px-6">
        <Link to={ROUTES.home} className="rounded-md" aria-label="RootQuest, ir a Inicio">
          <BrandLogo />
        </Link>
      </header>
      <main id="contenido" tabIndex={-1} className="flex flex-1 items-center justify-center px-4 py-10 outline-none sm:px-6">
        <div className="w-full max-w-4xl">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
