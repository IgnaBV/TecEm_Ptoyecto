import { SlidersHorizontal } from 'lucide-react'
import { useId, useState } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Callout } from '../../components/ui/Callout.tsx'
import { describeMissionError } from '../../services/missionsService.ts'
import { predictAdaptive } from '../../services/aiService.ts'
import type { AdaptiveFeaturesInput, AdaptivePrediction } from '../../types/ai.ts'
import { difficultyBonusPct } from './reportPaths.ts'

interface SliderSpec {
  key: keyof AdaptiveFeaturesInput
  label: string
  min: number
  max: number
  step: number
  format: (value: number) => string
}

const SLIDERS: SliderSpec[] = [
  { key: 'difficulty', label: 'Dificultad de la misión', min: 1, max: 5, step: 1, format: (v) => `${v} / 5` },
  { key: 'accuracy', label: 'Precisión (órdenes correctas)', min: 0, max: 1, step: 0.05, format: (v) => `${Math.round(v * 100)} %` },
  { key: 'average_attempts', label: 'Intentos medios por misión', min: 1, max: 10, step: 0.1, format: (v) => v.toFixed(1) },
  { key: 'average_time_seconds', label: 'Tiempo medio por misión', min: 30, max: 1800, step: 30, format: (v) => `${Math.round(v / 60)} min` },
  { key: 'missions_completed', label: 'Misiones completadas (temario de 40)', min: 0, max: 40, step: 1, format: (v) => String(v) },
  { key: 'current_streak', label: 'Racha a la primera', min: 0, max: 40, step: 1, format: (v) => String(v) },
]

const INITIAL: AdaptiveFeaturesInput = {
  missions_completed: 8,
  accuracy: 0.75,
  average_attempts: 2,
  average_time_seconds: 300,
  current_streak: 2,
  difficulty: 3,
  progress_rate: 0.2,
}

/** Simulador del motor adaptativo (Gradient Boosting Regressor, datos sintéticos). */
export function AdaptiveDemo({ available }: { available: boolean }) {
  const baseId = useId()
  const [features, setFeatures] = useState<AdaptiveFeaturesInput>(INITIAL)
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<AdaptivePrediction | null>(null)
  const [error, setError] = useState<string | null>(null)

  const update = (key: keyof AdaptiveFeaturesInput, value: number) => {
    setFeatures((prev) => {
      const next = { ...prev, [key]: value }
      next.current_streak = Math.min(next.current_streak, next.missions_completed)
      next.progress_rate = Math.round((next.missions_completed / 40) * 10000) / 10000
      return next
    })
  }

  const run = async () => {
    setPending(true)
    setError(null)
    try {
      setResult(await predictAdaptive(features))
    } catch (err) {
      setResult(null)
      setError(describeMissionError(err))
    } finally {
      setPending(false)
    }
  }

  const predicted = result?.predicted_attempts ?? null
  const gauge = predicted === null ? 0 : ((predicted - 1) / 9) * 100

  return (
    <AppWindow title="simulador_gbr.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <SlidersHorizontal aria-hidden="true" className="size-5 text-accent" />
        <h2 className="text-lg font-semibold text-fg">Simulador de dificultad</h2>
        <Badge tone="warning">datos sintéticos</Badge>
      </div>
      <p className="text-sm text-fg-muted">
        Ajusta un perfil de estudiante y el Gradient Boosting estimará cuántos intentos necesitará en la siguiente
        misión. Esa estimación alimenta la bonificación adaptativa del ranking.
      </p>

      <div className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
        {SLIDERS.map((slider) => {
          const id = `${baseId}-${slider.key}`
          const value = features[slider.key]
          return (
            <div key={slider.key} className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between gap-2 text-sm">
                <label htmlFor={id} className="text-fg-muted">
                  {slider.label}
                </label>
                <span className="font-mono text-xs text-fg">{slider.format(value)}</span>
              </div>
              <input
                id={id}
                type="range"
                min={slider.min}
                max={slider.key === 'current_streak' ? features.missions_completed : slider.max}
                step={slider.step}
                value={value}
                disabled={!available}
                onChange={(event) => update(slider.key, Number(event.target.value))}
                className="h-2 w-full cursor-pointer appearance-none rounded-full bg-surface-overlay accent-[var(--color-accent)] disabled:cursor-not-allowed"
              />
            </div>
          )
        })}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => void run()} loading={pending} disabled={!available}>
          Predecir intentos
        </Button>
        <span className="font-mono text-xs text-fg-muted">{`avance del temario: ${Math.round(features.progress_rate * 100)} %`}</span>
      </div>

      {!available ? <Callout tone="warning">El motor adaptativo no está cargado en el servidor.</Callout> : null}
      {error ? <Callout tone="danger">{error}</Callout> : null}

      {result && predicted !== null ? (
        <div aria-live="polite" className="animate-scale-in grid gap-4 rounded-md border border-line bg-surface-sunken/60 p-4 sm:grid-cols-[auto_1fr] sm:items-center">
          <div className="perspective-1000">
            <div className="preserve-3d flex size-28 items-center justify-center rounded-full border border-accent/40 bg-accent-soft [transform:rotateX(18deg)] animate-glow">
              <span className="text-4xl font-bold text-accent tabular-nums">{predicted.toFixed(1)}</span>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <p className="text-sm text-fg">
              Intentos estimados para la siguiente misión <span className="text-fg-muted">(escala 1–10)</span>
            </p>
            <div
              role="meter"
              aria-label="Intentos estimados"
              aria-valuemin={1}
              aria-valuemax={10}
              aria-valuenow={Number(predicted.toFixed(2))}
              className="h-2.5 overflow-hidden rounded-full bg-surface-overlay"
            >
              <div className="h-full origin-left rounded-full bg-accent [animation:bar-grow_0.7s_ease-out_both]" style={{ width: `${gauge}%` }} />
            </div>
            <p className="text-sm text-fg-muted">
              Bonificación por esfuerzo según la política v1.0:{' '}
              <span className="font-mono text-accent">{`+${Math.round(difficultyBonusPct(predicted) * 100)} %`}</span> de la
              XP base.
            </p>
            <p className="font-mono text-[11px] text-fg-muted">{`${result.model} v${result.model_version}${result.clipped ? ' · recortado a [1, 10]' : ''}`}</p>
          </div>
        </div>
      ) : null}
    </AppWindow>
  )
}
