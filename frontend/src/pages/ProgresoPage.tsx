import { ChartLine } from 'lucide-react'
import { PlaceholderPage } from './PlaceholderPage.tsx'

export function ProgresoPage() {
  return (
    <PlaceholderPage
      process="progreso.exe"
      title="Mi progreso"
      description="Seguimiento personal del aprendizaje."
      icon={ChartLine}
      upcoming="Contendrá tu avance por temas, misiones completadas y logros obtenidos."
    />
  )
}
