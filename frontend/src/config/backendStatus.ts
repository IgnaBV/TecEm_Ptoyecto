import type { StatusTone } from '../components/ui/StatusIndicator.tsx'
import type { BackendStatus } from '../hooks/useBackendHealth.ts'

export interface BackendStatusMeta {
  label: string
  tone: StatusTone
  summary: string
}

/** Textos y tono visual de cada estado del backend. */
export const BACKEND_STATUS_META: Record<BackendStatus, BackendStatusMeta> = {
  loading: { label: 'Comprobando…', tone: 'neutral', summary: 'Consultando el estado del backend.' },
  online: { label: 'En línea', tone: 'success', summary: 'El backend y la base de datos responden correctamente.' },
  degraded: {
    label: 'Degradado',
    tone: 'warning',
    summary: 'El backend responde, pero la base de datos presenta problemas.',
  },
  offline: { label: 'Sin conexión', tone: 'danger', summary: 'No se pudo obtener el estado del backend.' },
}
