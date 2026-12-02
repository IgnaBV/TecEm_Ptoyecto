import { Menu } from 'lucide-react'
import { Link } from 'react-router'
import { BrandLogo } from '../components/BrandLogo.tsx'
import { AccountMenu } from '../components/AccountMenu.tsx'
import { HeaderBackendStatus } from '../components/HeaderBackendStatus.tsx'

interface TopbarProps {
  controlsId: string
  menuOpen: boolean
  onOpenMenu: () => void
}

/** Cabecera superior: logo, estado del backend y, en tablet/móvil, botón del menú. */
export function Topbar({ controlsId, menuOpen, onOpenMenu }: TopbarProps) {
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface/90 px-4 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-controls={controlsId}
        aria-expanded={menuOpen}
        aria-label="Abrir menú de navegación"
        className="rounded-md p-2 text-fg-muted hover:bg-surface-overlay hover:text-fg lg:hidden"
      >
        <Menu aria-hidden="true" className="size-5" />
      </button>
      <Link to="/" className="rounded-md" aria-label="RootQuest, ir a Inicio">
        <BrandLogo />
      </Link>
      <div className="ml-auto flex items-center gap-3">
        <HeaderBackendStatus />
        <AccountMenu />
      </div>
    </header>
  )
}
