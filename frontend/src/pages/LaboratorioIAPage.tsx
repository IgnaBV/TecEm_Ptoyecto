import { BrainCircuit } from 'lucide-react'
import { PlaceholderPage } from './PlaceholderPage.tsx'

export function LaboratorioIAPage() {
  return (
    <PlaceholderPage
      process="laboratorio_ia.exe"
      title="Laboratorio IA"
      description="Aprendizaje asistido por inteligencia artificial."
      icon={BrainCircuit}
      upcoming="Contendrá un asistente con IA que explicará conceptos y dará pistas sobre los ejercicios del laboratorio."
    />
  )
}
