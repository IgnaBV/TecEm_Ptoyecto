import type { LucideIcon } from 'lucide-react'
import { useCountUp } from '../../hooks/useCountUp.ts'

interface StatTileProps {
  label: string
  value: number | null
  icon?: LucideIcon
  /** Formato del número final (por defecto entero con separador de miles). */
  format?: (value: number) => string
  hint?: string
}

const defaultFormat = (value: number) => Math.round(value).toLocaleString('es-ES')

/** Indicador del dashboard con contador animado. `null` se muestra como "—" (sin datos). */
export function StatTile({ label, value, icon: Icon, format = defaultFormat, hint }: StatTileProps) {
  const animated = useCountUp(value ?? 0)
  return (
    <div className="glass group relative overflow-hidden rounded-window border p-4 transition-[border-color,box-shadow,translate] duration-300 hover:-translate-y-0.5 hover:border-accent/40 hover:glow-accent">
      <span
        aria-hidden="true"
        className="pointer-events-none absolute -top-10 -right-10 size-28 rounded-full bg-accent/10 blur-2xl transition-opacity duration-300 group-hover:opacity-100"
      />
      <div className="flex items-center justify-between gap-2">
        <p className="font-mono text-[11px] tracking-wider text-fg-muted uppercase">{label}</p>
        {Icon ? <Icon aria-hidden="true" className="size-4 text-accent" /> : null}
      </div>
      <p className="mt-2 text-2xl font-bold tracking-tight text-fg tabular-nums sm:text-3xl">
        <span aria-hidden="true">{value === null ? '—' : format(animated)}</span>
        <span className="sr-only">{value === null ? 'sin datos' : format(value)}</span>
      </p>
      {hint ? <p className="mt-1 text-xs text-fg-muted">{hint}</p> : null}
    </div>
  )
}
