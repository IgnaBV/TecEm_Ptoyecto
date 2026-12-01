import { Swords } from 'lucide-react'
import { PlaceholderPage } from './PlaceholderPage.tsx'

export function MisionesPage() {
  return (
    <PlaceholderPage
      process="misiones.exe"
      title="Misiones"
      description="Retos guiados sobre Sistemas Operativos."
      icon={Swords}
      upcoming="Contendrá misiones prácticas por temas (procesos, memoria, sistema de archivos, permisos…) que se resuelven en el laboratorio."
    />
  )
}
