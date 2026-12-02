import { X } from 'lucide-react'
import { NavLink } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { NAV_ITEMS } from '../config/navigation.ts'

interface SidebarProps {
  id: string
  /** Estado del drawer en tablet/móvil. En desktop el sidebar siempre está visible. */
  open: boolean
  onClose: () => void
}

export function Sidebar({ id, open, onClose }: SidebarProps) {
  return (
    <>
      {/* Fondo del drawer (solo < lg) */}
      <div
        aria-hidden="true"
        onClick={onClose}
        className={`fixed inset-0 z-30 bg-black/60 backdrop-blur-sm transition-opacity lg:hidden ${
          open ? 'opacity-100' : 'pointer-events-none opacity-0'
        }`}
      />

      <aside
        id={id}
        aria-label="Navegación principal"
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-line bg-surface/80 p-4 backdrop-blur-xl lg:bg-transparent lg:backdrop-blur-none transition-[translate,visibility] duration-200 ease-out lg:visible lg:top-16 lg:z-10 lg:translate-x-0 lg:border-r-0 lg:pr-0 ${
          open ? 'visible translate-x-0' : 'invisible -translate-x-full'
        }`}
      >
        <div className="mb-3 flex justify-end lg:hidden">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-fg-muted hover:bg-surface-overlay hover:text-fg"
            aria-label="Cerrar menú de navegación"
          >
            <X aria-hidden="true" className="size-5" />
          </button>
        </div>

        <AppWindow as="div" title="índice" className="flex min-h-0 flex-col" bodyClassName="min-h-0 overflow-y-auto p-2">
          <nav aria-label="Secciones">
            <ul className="flex flex-col gap-0.5">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={to === '/'}
                    onClick={onClose}
                    className={({ isActive }) =>
                      `group flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                        isActive ? 'bg-accent-soft text-fg' : 'text-fg-muted hover:bg-surface-overlay hover:text-fg'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          aria-hidden="true"
                          className={`size-4 ${isActive ? 'text-accent' : 'text-fg-muted group-hover:text-fg'}`}
                        />
                        {label}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </AppWindow>

        <p className="mt-auto px-1 pt-4 font-mono text-[11px] text-fg-muted">rootquest v1.0 · fases 1–10</p>
      </aside>
    </>
  )
}
