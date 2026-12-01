import { Badge } from './Badge.tsx'

interface PlaceholderStateProps {
  /** Qué contendrá la sección cuando se implemente. */
  upcoming: string
}

/** Estado provisional para secciones aún no implementadas. */
export function PlaceholderState({ upcoming }: PlaceholderStateProps) {
  return (
    <div className="rounded-md border border-dashed border-line bg-surface-sunken/60 p-4 sm:p-5">
      <Badge tone="accent">Disponible en una fase posterior</Badge>
      <p className="mt-3 text-sm text-fg-muted">
        <span className="font-mono text-xs text-fg-muted">contendrá: </span>
        <span className="text-fg">{upcoming}</span>
      </p>
    </div>
  )
}
