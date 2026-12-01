import { Trophy } from 'lucide-react'
import { PlaceholderPage } from './PlaceholderPage.tsx'

export function RankingPage() {
  return (
    <PlaceholderPage
      process="ranking.exe"
      title="Ranking"
      description="Clasificación de estudiantes."
      icon={Trophy}
      upcoming="Contendrá la clasificación de estudiantes según la puntuación obtenida al completar misiones."
    />
  )
}
