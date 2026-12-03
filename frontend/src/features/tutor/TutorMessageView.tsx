import { TriangleAlert, Info } from 'lucide-react'
import { sanitize, toSingleLine } from '../lab/sanitize.ts'
import { Button } from '../../components/ui/Button.tsx'
import type { TutorEntry } from '../../hooks/useTutor.ts'
import type { TutorResponse } from '../../types/tutor.ts'
import { CommandBlock } from './CommandBlock.tsx'
import { guidanceHeaderText, responseKindLabel } from './tutorLabels.ts'
import { renderTutorText } from './tutorText.ts'

const KIND_TONE: Partial<Record<TutorResponse['response_type'], string>> = {
  command_recommendation: 'text-accent',
  error_explanation: 'text-danger',
  unsupported_command: 'text-warning',
  clarification: 'text-warning',
  abstention: 'text-fg-muted',
}

interface TutorMessageViewProps {
  entry: TutorEntry
  /** Inserta un comando recomendado en la terminal (sin ejecutarlo). */
  onInsert?: ((command: string) => void) | undefined
  /** Solo para confirmaciones de ayuda sobre la misión. */
  onAcceptAssistance?: (() => void) | undefined
  onDeclineAssistance?: (() => void) | undefined
  /** Solo para diagnósticos con oferta de orientación ("Ver cómo avanzar"). */
  onRequestGuidance?: (() => void) | undefined
  /** Desactiva los botones de la confirmación (p. ej. mientras el tutor responde). */
  actionsDisabled?: boolean
}

function Text({ value, className = '' }: { value: string; className?: string }) {
  return <p className={`whitespace-pre-line break-words ${className}`}>{renderTutorText(value)}</p>
}

/** Un mensaje de la conversación: la pregunta del usuario o la respuesta del tutor. */
export function TutorMessageView({
  entry,
  onInsert,
  onAcceptAssistance,
  onDeclineAssistance,
  onRequestGuidance,
  actionsDisabled = false,
}: TutorMessageViewProps) {
  if (entry.role === 'user') {
    return (
      <li className="flex justify-end" data-testid="tutor-user-message">
        <p className="sr-only">Tú:</p>
        <p className="max-w-[85%] whitespace-pre-line break-words rounded-md bg-accent-soft px-3 py-2 text-sm text-fg">
          {toSingleLine(entry.text)}
        </p>
      </li>
    )
  }

  const { response } = entry
  const kind = responseKindLabel(response)
  const canInsert = response.can_insert && response.command !== null
  const diagnosis = response.diagnosis
  const isConfirmation = response.response_type === 'assistance_confirmation'
  const choice = entry.role === 'tutor' ? entry.assistance : undefined
  const guidanceHeader = response.response_type === 'mission_guidance' ? guidanceHeaderText(response) : null
  const offersGuidance = response.assistance_offer && !entry.guidanceRequested

  return (
    <li data-testid="tutor-response" data-response-type={response.response_type}>
      <article
        aria-label={`Tutor: ${kind}`}
        className="rounded-md border border-line bg-surface-raised px-3 py-2.5 text-sm text-fg"
      >
        <p className={`font-mono text-[11px] uppercase tracking-wide ${KIND_TONE[response.response_type] ?? 'text-fg-muted'}`}>
          {kind}
        </p>
        {guidanceHeader ? <p className="mt-0.5 font-mono text-[11px] text-fg-muted">{guidanceHeader}</p> : null}
        {response.title ? <h3 className="mt-0.5 font-semibold text-fg">{toSingleLine(response.title)}</h3> : null}
        <Text value={response.message} className="mt-1 leading-relaxed" />

        {diagnosis && diagnosis.raw_input ? (
          <div className="mt-2 rounded-md border border-line bg-surface-sunken px-2.5 py-1.5 font-mono text-xs">
            <p className="text-fg">
              <span className="text-prompt">$ </span>
              {toSingleLine(diagnosis.raw_input)}
            </p>
            {diagnosis.stderr ? <p className="mt-1 whitespace-pre-line break-words text-danger">{sanitize(diagnosis.stderr)}</p> : null}
          </div>
        ) : null}

        {response.explanation ? <Text value={response.explanation} className="mt-1.5 text-sm leading-relaxed text-fg-muted" /> : null}

        {offersGuidance && onRequestGuidance ? (
          <div className="mt-3">
            <Button variant="secondary" onClick={onRequestGuidance} disabled={actionsDisabled} className="px-3 py-1.5 text-xs">
              Ver cómo avanzar
            </Button>
          </div>
        ) : null}

        {isConfirmation && onAcceptAssistance && onDeclineAssistance ? (
          choice === undefined ? (
            <div className="mt-3 flex flex-wrap gap-2">
              <Button variant="primary" onClick={onAcceptAssistance} disabled={actionsDisabled} className="px-3 py-1.5 text-xs">
                Recibir ayuda
              </Button>
              <Button variant="secondary" onClick={onDeclineAssistance} disabled={actionsDisabled} className="px-3 py-1.5 text-xs">
                Continuar por mi cuenta
              </Button>
            </div>
          ) : (
            <p className="mt-3 text-xs text-fg-muted">
              {choice === 'accepted' ? 'Has pedido ayuda sobre la misión.' : 'Has elegido intentarlo solo.'}
            </p>
          )
        ) : null}

        {response.autonomy_affected ? (
          <p className="mt-2 flex items-start gap-2 rounded-md border border-warning/30 bg-warning/10 px-2.5 py-1.5 text-xs text-warning">
            <TriangleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
            <span>Has utilizado asistencia en esta misión: ya no optas a la bonificación por autonomía (+5 %). Tu XP base no cambia.</span>
          </p>
        ) : null}

        {response.command ? (
          <CommandBlock command={response.command} label="Comando" onInsert={canInsert ? onInsert : undefined} />
        ) : null}

        {response.syntax ? (
          <p className="mt-2 text-xs text-fg-muted">
            Sintaxis: <code className="font-mono text-fg">{toSingleLine(response.syntax)}</code>
          </p>
        ) : null}

        {response.example ? <CommandBlock command={response.example} label="Ejemplo" /> : null}

        {response.missing_parameters.length > 0 ? (
          <p className="mt-2 text-xs text-fg-muted">
            Falta indicar: <span className="text-fg">{response.missing_parameters.map(toSingleLine).join(', ')}</span>
          </p>
        ) : null}

        {response.candidates.length > 0 ? (
          <div className="mt-2 text-xs text-fg-muted">
            <p>Nombres que hay ahora mismo:</p>
            <ul className="mt-1 flex flex-wrap gap-1.5" aria-label="Nombres posibles">
              {response.candidates.map((candidate) => (
                <li key={candidate}>
                  <code className="rounded-sm border border-line bg-surface-sunken px-1.5 py-0.5 font-mono text-fg">
                    {toSingleLine(candidate)}
                  </code>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {response.warnings.length > 0 ? (
          <ul aria-label="Advertencias" className="mt-2 flex flex-col gap-1">
            {response.warnings.map((warning, index) => (
              <li
                key={index}
                className="flex items-start gap-2 rounded-md border border-warning/30 bg-warning/10 px-2.5 py-1.5 text-xs text-warning"
              >
                <TriangleAlert aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
                <span className="whitespace-pre-line break-words">{renderTutorText(warning)}</span>
              </li>
            ))}
          </ul>
        ) : null}

        {response.notes.length > 0 ? (
          <ul aria-label="Notas" className="mt-2 flex flex-col gap-0.5">
            {response.notes.map((note, index) => (
              <li key={index} className="flex items-start gap-2 text-xs text-fg-muted">
                <Info aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
                <span className="whitespace-pre-line break-words">{renderTutorText(note)}</span>
              </li>
            ))}
          </ul>
        ) : null}
      </article>
    </li>
  )
}
