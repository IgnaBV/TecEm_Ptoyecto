import { BrainCircuit, FlaskConical, Swords, Terminal, Trophy } from 'lucide-react'
import { BackendHealthWindow } from '../components/BackendHealthWindow.tsx'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Kicker } from '../components/ui/Kicker.tsx'
import { Tilt3D } from '../components/ui/Tilt3D.tsx'
import { ROUTES } from '../config/navigation.ts'

interface LessonStep {
  process: string
  title: string
  description: string
}

/** Ciclo de aprendizaje de cada misión. */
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

const FEATURES = [
  { title: 'Terminal simulada', description: 'Comandos Linux reales en un sistema de archivos virtual y seguro.', icon: Terminal },
  { title: 'Misiones guiadas', description: 'Un temario por capítulos con objetivos, pistas y validación.', icon: Swords },
  { title: 'Ranking adaptativo', description: 'XP, posiciones y bonificaciones calculadas por un modelo de IA.', icon: Trophy },
  { title: 'Laboratorio IA', description: 'Datasets, métricas y demos en vivo de los dos modelos.', icon: BrainCircuit },
] as const

const CUBE_FACES = [
  ['front', '>_'],
  ['back', 'ls'],
  ['right', 'cd'],
  ['left', 'pwd'],
  ['top', 'IA'],
  ['bottom', 'XP'],
] as const

/** Cubo 3D decorativo del hero (se detiene con prefers-reduced-motion). */
function HeroCube() {
  return (
    <div aria-hidden="true" className="perspective-1000 hidden py-6 sm:block">
      <div className="animate-float">
        <div className="cube" style={{ ['--cube-size' as string]: '8.5rem' }}>
          {CUBE_FACES.map(([face, text]) => (
            <span key={face} className={`cube__face cube__face--${face} text-2xl font-bold`}>
              {text}
            </span>
          ))}
        </div>
      </div>
    </div>
  )
}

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
            Ya puedes completar misiones, ganar XP, competir en el ranking y explorar cómo piensa la IA en el
            Laboratorio IA.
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

        <div className="flex flex-col items-center gap-8">
          <HeroCube />
          <div className="w-full">
            <BackendHealthWindow />
          </div>
        </div>
      </section>

      <section aria-labelledby="features-title">
        <Kicker>{'// qué incluye'}</Kicker>
        <h2 id="features-title" className="mt-2 text-2xl font-bold tracking-tight text-fg sm:text-3xl">
          Todo lo que necesitas para practicar
        </h2>
        <ul className="stagger mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ title, description, icon: Icon }) => (
            <li key={title}>
              <Tilt3D className="h-full">
                <div className="glass h-full rounded-window border p-5 transition-[border-color,box-shadow] duration-300 hover:border-accent/40 hover:glow-accent">
                  <span className="flex size-10 items-center justify-center rounded-md border border-accent/40 bg-accent-soft text-accent">
                    <Icon aria-hidden="true" className="size-5" />
                  </span>
                  <h3 className="mt-4 font-semibold text-fg">{title}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-fg-muted">{description}</p>
                </div>
              </Tilt3D>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="lessons-title">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Kicker>{'// cómo aprendes'}</Kicker>
            <h2 id="lessons-title" className="mt-2 text-2xl font-bold tracking-tight text-fg sm:text-3xl">
              Así funciona cada misión
            </h2>
          </div>
          <Badge tone="success">Disponible</Badge>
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
