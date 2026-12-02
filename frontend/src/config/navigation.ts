import { BrainCircuit, House, ChartLine, Swords, Terminal, Trophy, type LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

/** Rutas del contrato (docs/CONTRACT_PHASE1.md). */
export const ROUTES = {
  home: '/',
  laboratorio: '/laboratorio',
  misiones: '/misiones',
  misionActiva: '/misiones/activa',
  ranking: '/ranking',
  progreso: '/progreso',
  laboratorioIA: '/laboratorio-ia',
  acceso: '/acceso',
  registro: '/registro',
  perfil: '/perfil',
} as const

export const NAV_ITEMS: readonly NavItem[] = [
  { to: ROUTES.home, label: 'Inicio', icon: House },
  { to: ROUTES.laboratorio, label: 'Laboratorio', icon: Terminal },
  { to: ROUTES.misiones, label: 'Misiones', icon: Swords },
  { to: ROUTES.ranking, label: 'Ranking', icon: Trophy },
  { to: ROUTES.progreso, label: 'Mi progreso', icon: ChartLine },
  { to: ROUTES.laboratorioIA, label: 'Laboratorio IA', icon: BrainCircuit },
]
