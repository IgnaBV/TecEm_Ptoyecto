import { Terminal } from 'lucide-react'
import { PlaceholderPage } from './PlaceholderPage.tsx'

export function LaboratorioPage() {
  return (
    <PlaceholderPage
      process="laboratorio.exe"
      title="Laboratorio"
      description="Entorno de práctica con una terminal Linux simulada."
      icon={Terminal}
      upcoming="Contendrá una terminal Linux simulada en el navegador para practicar comandos y conceptos de Sistemas Operativos de forma segura."
    />
  )
}
