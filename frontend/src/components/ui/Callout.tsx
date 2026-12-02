import { CircleAlert, CircleCheck, Info, TriangleAlert, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

/**
 * Aviso en línea (Fase 10, reglas de diseño de los avisos):
 * - `info` explica, `success` confirma, `warning` advierte sin bloquear y `danger` informa
 *   de un error. El tono nunca es el único indicador: siempre hay icono y texto.
 * - Los errores usan `role="alert"`; el resto `role="status"` (no interrumpen).
 * - Como mucho una acción, a la derecha en escritorio y debajo en móvil.
 */
export type CalloutTone = 'info' | 'success' | 'warning' | 'danger'

const tones: Record<CalloutTone, { icon: LucideIcon; classes: string; iconClass: string }> = {
  info: { icon: Info, classes: 'border-accent/35 bg-accent-soft', iconClass: 'text-accent' },
  success: { icon: CircleCheck, classes: 'border-success/35 bg-success/10', iconClass: 'text-success' },
  warning: { icon: TriangleAlert, classes: 'border-warning/35 bg-warning/10', iconClass: 'text-warning' },
  danger: { icon: CircleAlert, classes: 'border-danger/40 bg-danger/10', iconClass: 'text-danger' },
}

interface CalloutProps {
  tone?: CalloutTone
  title?: string
  children?: ReactNode
  action?: ReactNode
  className?: string
}

export function Callout({ tone = 'info', title, children, action, className = '' }: CalloutProps) {
  const { icon: Icon, classes, iconClass } = tones[tone]
  return (
    <div
      role={tone === 'danger' ? 'alert' : 'status'}
      className={`animate-fade-in flex flex-col gap-3 rounded-md border p-3.5 text-sm backdrop-blur-sm sm:flex-row sm:items-center sm:justify-between ${classes} ${className}`}
    >
      <div className="flex min-w-0 items-start gap-3">
        <Icon aria-hidden="true" className={`mt-0.5 size-4 shrink-0 ${iconClass}`} />
        <div className="min-w-0">
          {title ? <p className="font-medium text-fg">{title}</p> : null}
          {children ? <div className={title ? 'mt-0.5 text-fg-muted' : 'text-fg'}>{children}</div> : null}
        </div>
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  )
}
