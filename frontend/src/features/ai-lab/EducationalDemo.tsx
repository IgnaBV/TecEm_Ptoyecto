import { MessageSquareText, Send } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { AppWindow } from '../../components/ui/AppWindow.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Callout } from '../../components/ui/Callout.tsx'
import { describeMissionError } from '../../services/missionsService.ts'
import { predictEducational } from '../../services/aiService.ts'
import type { EducationalPrediction } from '../../types/ai.ts'
import { HBarChart } from '../charts/Charts.tsx'
import { EXAMPLE_PHRASES, INTENT_LABELS } from './reportPaths.ts'

const REASONS: Record<string, string> = {
  empty_input: 'Entrada vacía',
  invalid_input: 'Entrada no válida',
  out_of_scope: 'Fuera de alcance',
  low_confidence: 'Confianza baja',
  ambiguous: 'Ambigua',
}

/** Demostración del motor educativo (TF-IDF + Logistic Regression). Nunca ejecuta comandos. */
export function EducationalDemo({ available }: { available: boolean }) {
  const inputId = useId()
  const [text, setText] = useState('')
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<EducationalPrediction | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async (phrase: string) => {
    setPending(true)
    setError(null)
    try {
      setResult(await predictEducational(phrase))
    } catch (err) {
      setResult(null)
      setError(describeMissionError(err))
    } finally {
      setPending(false)
    }
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (text.trim()) void run(text.trim())
  }

  return (
    <AppWindow title="demo_nlp.exe" bodyClassName="flex flex-col gap-4 p-5 sm:p-6">
      <div className="flex items-center gap-2">
        <MessageSquareText aria-hidden="true" className="size-5 text-accent" />
        <h2 className="text-lg font-semibold text-fg">Pregúntale al tutor</h2>
      </div>
      <p className="text-sm text-fg-muted">
        Escribe lo que quieres hacer en lenguaje natural. El modelo clasifica la intención y recomienda un comando; si
        no está seguro, se abstiene.
      </p>
      <form onSubmit={onSubmit} className="flex flex-col gap-2 sm:flex-row">
        <label htmlFor={inputId} className="sr-only">
          Frase para el tutor
        </label>
        <input
          id={inputId}
          value={text}
          maxLength={300}
          onChange={(event) => setText(event.target.value)}
          placeholder="p. ej. quiero copiar un archivo"
          disabled={!available}
          className="glass min-h-10 flex-1 rounded-md border px-3 py-2 text-sm text-fg placeholder:text-fg-muted/70 focus:border-accent/60 focus:outline-none disabled:opacity-60"
        />
        <Button type="submit" loading={pending} disabled={!available || !text.trim()}>
          <Send aria-hidden="true" className="size-4" />
          Analizar
        </Button>
      </form>
      <div className="flex flex-wrap gap-2">
        {EXAMPLE_PHRASES.map((phrase) => (
          <button
            key={phrase}
            type="button"
            disabled={!available || pending}
            onClick={() => {
              setText(phrase)
              void run(phrase)
            }}
            className="rounded-full border border-line px-3 py-1 font-mono text-[11px] text-fg-muted transition-colors hover:border-accent/50 hover:text-fg disabled:opacity-50"
          >
            {phrase}
          </button>
        ))}
      </div>

      {!available ? <Callout tone="warning">El motor educativo no está cargado en el servidor.</Callout> : null}
      {error ? <Callout tone="danger">{error}</Callout> : null}

      {result ? (
        <div aria-live="polite" className="animate-scale-in flex flex-col gap-3 rounded-md border border-line bg-surface-sunken/60 p-4">
          <div className="flex flex-wrap items-center gap-2">
            {result.accepted ? <Badge tone="success">aceptada</Badge> : <Badge tone="warning">se abstiene</Badge>}
            {result.abstention_reason ? <Badge>{REASONS[result.abstention_reason] ?? result.abstention_reason}</Badge> : null}
            {result.confidence !== null ? <Badge tone="accent">{`confianza ${Math.round(result.confidence * 100)} %`}</Badge> : null}
          </div>
          {result.accepted && result.command ? (
            <p className="font-mono text-sm">
              <span className="text-prompt">user@rootquest:~$ </span>
              <span className="text-fg">{result.example ?? result.command}</span>
            </p>
          ) : null}
          <p className="text-sm text-fg">{result.message}</p>
          {result.syntax ? <p className="font-mono text-xs text-fg-muted">{`Sintaxis: ${result.syntax}`}</p> : null}
          {result.candidates.length > 0 ? (
            <HBarChart
              title="Probabilidad de cada intención"
              max={1}
              data={result.candidates.map((candidate, index) => ({
                label: INTENT_LABELS[candidate.intent] ?? candidate.intent,
                value: candidate.probability,
                display: `${Math.round(candidate.probability * 100)} %`,
                tone: index === 0 ? 'accent' : 'muted',
              }))}
            />
          ) : null}
        </div>
      ) : null}
    </AppWindow>
  )
}
