export type StatusTone = 'success' | 'warning' | 'danger' | 'neutral'

const toneClasses: Record<StatusTone, { badge: string; dot: string }> = {
  success: { badge: 'border-success/30 bg-success/10 text-success', dot: 'bg-success' },
  warning: { badge: 'border-warning/30 bg-warning/10 text-warning', dot: 'bg-warning' },
  danger: { badge: 'border-danger/30 bg-danger/10 text-danger', dot: 'bg-danger' },
  neutral: { badge: 'border-line bg-surface-overlay/50 text-fg-muted', dot: 'bg-fg-muted' },
}

interface StatusIndicatorProps {
  tone: StatusTone
  label: string
  /** Anima el punto (p. ej. mientras se comprueba). */
  pulse?: boolean
  /** Variante compacta sin borde (cabecera). */
  compact?: boolean
}

/** Píldora mono con punto de color para mostrar un estado. */
export function StatusIndicator({ tone, label, pulse = false, compact = false }: StatusIndicatorProps) {
  const classes = toneClasses[tone]
  const shape = compact ? '' : `rounded-full border px-2.5 py-1 ${classes.badge}`
  return (
    <span className={`inline-flex items-center gap-2 font-mono text-xs ${shape}`}>
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${classes.dot} ${pulse ? 'animate-pulse' : ''}`} />
      {label}
    </span>
  )
}
