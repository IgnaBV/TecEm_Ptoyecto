import { Terminal } from 'lucide-react'

export function BrandLogo() {
  return (
    <span className="flex items-center gap-2.5">
      <span className="flex size-8 items-center justify-center rounded-md bg-accent text-on-accent">
        <Terminal aria-hidden="true" className="size-4.5" strokeWidth={2.5} />
      </span>
      <span className="text-lg font-bold tracking-tight text-fg">RootQuest</span>
    </span>
  )
}
