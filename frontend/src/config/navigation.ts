import { BrainCircuit, GraduationCap, House, ChartLine, Swords, Terminal, Trophy, type LucideIcon } from 'lucide-react'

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
  clases: '/clases',
  clase: '/clases/:classId',
  retoNuevo: '/clases/:classId/retos/nuevo',
  retoEditar: '/clases/:classId/retos/:challengeId/editar',
  retoIntento: '/clases/:classId/intentos/:attemptId',
} as const

export const NAV_ITEMS: readonly NavItem[] = [
  { to: ROUTES.home, label: 'Inicio', icon: House },
  { to: ROUTES.laboratorio, label: 'Laboratorio', icon: Terminal },
  { to: ROUTES.misiones, label: 'Misiones', icon: Swords },
  { to: ROUTES.clases, label: 'Clases', icon: GraduationCap },
  { to: ROUTES.ranking, label: 'Ranking', icon: Trophy },
  { to: ROUTES.progreso, label: 'Mi progreso', icon: ChartLine },
  { to: ROUTES.laboratorioIA, label: 'Laboratorio IA', icon: BrainCircuit },
]

const enc = encodeURIComponent

/** Rutas con parámetros del módulo de clases (Fase 8.1-8.3). */
export const classPath = (classId: string): string => `/clases/${enc(classId)}`
export const newChallengePath = (classId: string): string => `/clases/${enc(classId)}/retos/nuevo`
export const editChallengePath = (classId: string, challengeId: string): string =>
  `/clases/${enc(classId)}/retos/${enc(challengeId)}/editar`
export const attemptPath = (classId: string, attemptId: string): string =>
  `/clases/${enc(classId)}/intentos/${enc(attemptId)}`
