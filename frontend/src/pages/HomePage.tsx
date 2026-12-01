import { FlaskConical, Swords } from 'lucide-react'
import { BackendHealthWindow } from '../components/BackendHealthWindow.tsx'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Kicker } from '../components/ui/Kicker.tsx'
import { ROUTES } from '../config/navigation.ts'

interface LessonStep {
  process: string
  title: string
  description: string
}

/** Plan de cómo se estructurarán las lecciones (fase posterior, no son lecciones existentes). */
const LESSON_STEPS: readonly LessonStep[] = [
  {
    process: 'paso_1.exe',
    title: 'Lee',
    description: 'Una explicación breve del concepto, apoyada en ejemplos y diagramas sencillos.',
  },
  {
    process: 'paso_2.exe',
    title: 'Prueba',
    description: 'Practica los comandos en una terminal Linux simulada, sin riesgo para tu equipo.',
  },
  {
    process: 'paso_3.exe',
    title: 'Comprueba',
    description: 'Responde preguntas cortas para confirmar que has entendido lo que acabas de practicar.',
  },
]

export function HomePage() {
  return (
    <div className="flex flex-col gap-16 lg:gap-20">
      <section aria-labelledby="home-title" className="grid items-center gap-10 xl:grid-cols-[1.05fr_1fr]">
        <div>
          <Kicker>{'// sistemas operativos · práctica guiada'}</Kicker>
          <h1 id="home-title" className="mt-4 text-4xl leading-[1.05] font-bold tracking-tight text-fg sm:text-5xl">
            Entiende tu computadora, <span className="text-accent">ventana por ventana.</span>
          </h1>
          <p className="mt-5 max-w-xl text-base leading-relaxed text-fg-muted sm:text-lg">
            RootQuest es una plataforma educativa para aprender Sistemas Operativos practicando: una terminal Linux
            simulada, misiones guiadas, un asistente con inteligencia artificial y gamificación para seguir tu
            progreso.
          </p>
          <p className="mt-3 max-w-xl text-sm text-fg-muted">
            Ahora mismo, en la Fase 1, está disponible la estructura de la aplicación y la conexión real con el
            backend.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Button to={ROUTES.misiones}>
              <Swords aria-hidden="true" className="size-4" />
              Explorar misiones
            </Button>
            <Button to={ROUTES.laboratorio} variant="secondary">
              <FlaskConical aria-hidden="true" className="size-4" />
              Abrir el laboratorio
            </Button>
          </div>
        </div>

        <BackendHealthWindow />
      </section>

      <section aria-labelledby="lessons-title">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Kicker>{'// cómo se aprenderá'}</Kicker>
            <h2 id="lessons-title" className="mt-2 text-2xl font-bold tracking-tight text-fg sm:text-3xl">
              Así funcionarán las lecciones
            </h2>
          </div>
          <Badge tone="accent">Plan para una fase posterior</Badge>
        </div>
        <ol className="mt-6 grid gap-4 md:grid-cols-3">
          {LESSON_STEPS.map((step) => (
            <li key={step.process}>
              <AppWindow as="article" title={step.process} className="h-full" bodyClassName="p-5">
                <h3 className="text-lg font-semibold text-fg">{step.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-fg-muted">{step.description}</p>
              </AppWindow>
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}
