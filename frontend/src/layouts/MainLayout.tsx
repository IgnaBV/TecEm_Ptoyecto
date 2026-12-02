import { useCallback, useEffect, useState } from 'react'
import { Outlet } from 'react-router'
import { BackendHealthProvider } from '../components/BackendHealthProvider.tsx'
import { Sidebar } from './Sidebar.tsx'
import { Topbar } from './Topbar.tsx'

const SIDEBAR_ID = 'main-sidebar'

export function MainLayout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const closeMenu = useCallback(() => setMenuOpen(false), [])

  // Cierra el drawer con Escape.
  useEffect(() => {
    if (!menuOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [menuOpen])

  return (
    <BackendHealthProvider>
      <div className="relative min-h-dvh">
        <div className="app-backdrop" aria-hidden="true">
          <span className="app-backdrop__halo app-backdrop__halo--a" />
          <span className="app-backdrop__halo app-backdrop__halo--b" />
        </div>
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-surface-raised focus:px-3 focus:py-2 focus:text-sm"
        >
          Saltar al contenido
        </a>
        <Topbar controlsId={SIDEBAR_ID} menuOpen={menuOpen} onOpenMenu={() => setMenuOpen(true)} />
        <Sidebar id={SIDEBAR_ID} open={menuOpen} onClose={closeMenu} />
        <div className="flex min-h-[calc(100dvh-4rem)] flex-col lg:pl-72">
          <main
            id="contenido"
            tabIndex={-1}
            className="animate-fade-in mx-auto w-full max-w-6xl flex-1 px-4 py-8 outline-none sm:px-6 lg:px-10 lg:py-12"
          >
            <Outlet />
          </main>
        </div>
      </div>
    </BackendHealthProvider>
  )
}
