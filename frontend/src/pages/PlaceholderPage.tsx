import type { LucideIcon } from 'lucide-react'
import { useId } from 'react'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { PlaceholderState } from '../components/ui/PlaceholderState.tsx'

interface PlaceholderPageProps {
  /** Nombre del "proceso" en la barra de título (p. ej. `laboratorio.exe`). */
  process: string
  title: string
  description: string
  icon: LucideIcon
  upcoming: string
}

/** Plantilla común para las secciones aún no implementadas. */
export function PlaceholderPage({ process, title, description, icon, upcoming }: PlaceholderPageProps) {
  const titleId = useId()
  return (
    <AppWindow title={process} labelledBy={titleId} className="mx-auto max-w-3xl" bodyClassName="p-6 sm:p-8">
      <PageHeader titleId={titleId} kicker="// sección provisional" title={title} description={description} icon={icon} />
      <div className="mt-6">
        <PlaceholderState upcoming={upcoming} />
      </div>
    </AppWindow>
  )
}
