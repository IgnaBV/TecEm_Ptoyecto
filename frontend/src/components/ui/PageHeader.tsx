import type { LucideIcon } from 'lucide-react'
import { Kicker } from './Kicker.tsx'

interface PageHeaderProps {
  title: string
  kicker?: string
  description?: string
  icon?: LucideIcon
  /** Id del h1, para etiquetar el contenedor. */
  titleId?: string
}

export function PageHeader({ title, kicker, description, icon: Icon, titleId }: PageHeaderProps) {
  return (
    <header className="flex items-start gap-4">
      {Icon ? (
        <span className="mt-1 flex size-11 shrink-0 items-center justify-center rounded-md border border-accent/40 bg-accent-soft text-accent">
          <Icon aria-hidden="true" className="size-5" />
        </span>
      ) : null}
      <div className="min-w-0">
        {kicker ? <Kicker>{kicker}</Kicker> : null}
        <h1 id={titleId} className="mt-1 text-3xl font-bold tracking-tight text-fg sm:text-4xl">
          {title}
        </h1>
        {description ? <p className="mt-2 max-w-2xl text-base text-fg-muted">{description}</p> : null}
      </div>
    </header>
  )
}
