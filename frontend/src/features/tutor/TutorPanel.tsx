import { ChevronDown, ChevronUp, Eraser, RefreshCw, SendHorizontal, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { StatusIndicator, type StatusTone } from '../../components/ui/StatusIndicator.tsx'
import type { TutorApi, TutorAvailability } from '../../hooks/useTutor.ts'
import { TUTOR_MAX_MESSAGE_LENGTH } from '../../types/tutor.ts'
import { TutorMessageView } from './TutorMessageView.tsx'

export const TUTOR_WELCOME = 'Pregúntame cómo hacer algo en la terminal o pídeme que te explique un error.'

const AVAILABILITY_META: Record<TutorAvailability, { label: string; tone: StatusTone }> = {
  checking: { label: 'comprobando…', tone: 'neutral' },
  available: { label: 'disponible', tone: 'success' },
  no_model: { label: 'sin modelo (solo diagnóstico y ayuda rápida)', tone: 'warning' },
  offline: { label: 'sin conexión', tone: 'danger' },
}

interface TutorPanelProps {
  tutor: TutorApi
  /** Id del encabezado "Tutor" (etiqueta el panel o el diálogo que lo contiene). */
  headingId: string
  /** Inserta un comando recomendado en la terminal. Nunca lo ejecuta. */
  onInsert: (command: string) => void
  /** Aviso sobre la última inserción (p. ej. terminal ocupada). */
  insertNotice: string | null
  onDismissInsertNotice: () => void
  /** Botón de cerrar (solo en la hoja de pantallas pequeñas). */
  onClose?: (() => void) | undefined
}

/**
 * Mueve la conversación para que `target` quede alineado arriba (respetando el padding).
 * Usa `scrollTo` del contenedor, no `scrollIntoView`, para no mover la página ni robar el foco.
 */
function revealStart(container: HTMLElement, target: HTMLElement): void {
  const offset = target.getBoundingClientRect().top - container.getBoundingClientRect().top
  const padding = parseFloat(getComputedStyle(container).paddingTop) || 0
  const top = Math.max(0, container.scrollTop + offset - padding)
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (typeof container.scrollTo === 'function') {
    container.scrollTo({ top, behavior: reduceMotion ? 'auto' : 'smooth' })
  } else {
    container.scrollTop = top
  }
}

/** Contenido del panel del tutor: estado, conversación, sugerencias y campo de pregunta. */
export function TutorPanel({ tutor, headingId, onInsert, insertNotice, onDismissInsertNotice, onClose }: TutorPanelProps) {
  const inputId = useId()
  const counterId = useId()
  const [draft, setDraft] = useState('')
  const scrollRef = useRef<HTMLDivElement | null>(null)
  const listRef = useRef<HTMLUListElement | null>(null)
  const suggestionsListId = useId()
  const [suggestionsOpen, setSuggestionsOpen] = useState(false)
  const sending = tutor.status === 'sending'
  const meta = AVAILABILITY_META[tutor.availability]
  const trimmed = draft.trim()
  // Con conversación, las sugerencias pasan a chips pequeños plegables para no empujar los mensajes.
  const compactSuggestions = tutor.entries.length > 0
  // Plegadas solo se ve el error explicable: es la acción contextual más útil.
  const pinnedSuggestions = tutor.suggestions.filter((suggestion) => suggestion.action === 'explain_error')
  const visibleSuggestions = compactSuggestions && !suggestionsOpen ? pinnedSuggestions : tutor.suggestions

  // Al llegar un mensaje o "Consultando…", muestra el INICIO del mensaje más reciente.
  // Solo mueve la conversación (no el foco ni la página) y respeta reduced-motion.
  useEffect(() => {
    const container = scrollRef.current
    const latest = listRef.current?.lastElementChild
    if (container && latest instanceof HTMLElement) revealStart(container, latest)
  }, [tutor.entries.length, sending])

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (tutor.send(draft)) setDraft('')
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <header className="flex shrink-0 flex-col gap-2 border-b border-line px-4 py-3">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 id={headingId} className="text-base font-semibold text-fg">
              Tutor
            </h2>
            <p className="text-xs text-fg-muted">Te orienta según lo que pasa en tu terminal. Nunca ejecuta nada.</p>
          </div>
          {onClose ? (
            <button
              type="button"
              onClick={onClose}
              aria-label="Cerrar tutor"
              className="flex size-7 shrink-0 items-center justify-center rounded-sm bg-accent text-on-accent hover:bg-accent/85"
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p role="status" data-testid="tutor-availability" className="font-mono text-xs text-fg-muted">
            <span className="sr-only">Estado del tutor: </span>
            <StatusIndicator compact tone={meta.tone} label={meta.label} pulse={tutor.availability === 'checking'} />
          </p>
          <button
            type="button"
            onClick={tutor.clear}
            disabled={tutor.entries.length === 0 && tutor.error === null}
            className="inline-flex items-center gap-1.5 rounded-sm px-1.5 py-1 text-xs text-fg-muted hover:text-fg disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Eraser aria-hidden="true" className="size-3.5" />
            Limpiar conversación
          </button>
        </div>
      </header>

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        {tutor.entries.length === 0 ? <p className="text-sm text-fg-muted">{TUTOR_WELCOME}</p> : null}
        <ul ref={listRef} aria-live="polite" aria-label="Conversación con el tutor" className="flex flex-col gap-2.5">
          {tutor.entries.map((entry) => (
            <TutorMessageView
              key={entry.id}
              entry={entry}
              onInsert={onInsert}
              onAcceptAssistance={() => tutor.acceptAssistance(entry.id)}
              onDeclineAssistance={() => tutor.declineAssistance(entry.id)}
              onRequestGuidance={() => tutor.requestGuidance(entry.id)}
              actionsDisabled={sending}
            />
          ))}
        </ul>
        <div role="status" aria-live="polite" className="mt-3 font-mono text-xs text-fg-muted" data-testid="tutor-sending">
          {sending ? 'Consultando…' : ''}
        </div>
      </div>

      <div className="flex shrink-0 flex-col gap-2 border-t border-line px-4 py-3">
        {tutor.error ? (
          <div role="alert" className="flex items-start gap-2 rounded-md border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-fg">
            <p className="min-w-0 flex-1">{tutor.error.message}</p>
            {tutor.error.retryable !== false ? (
              <button
                type="button"
                onClick={tutor.retry}
                disabled={sending}
                className="inline-flex shrink-0 items-center gap-1 rounded-sm border border-line px-1.5 py-0.5 text-fg hover:border-accent/60"
              >
                <RefreshCw aria-hidden="true" className="size-3" />
                Reintentar
              </button>
            ) : null}
            <button
              type="button"
              onClick={tutor.dismissError}
              aria-label="Cerrar error"
              className="shrink-0 rounded-sm p-0.5 text-fg-muted hover:text-fg"
            >
              <X aria-hidden="true" className="size-3.5" />
            </button>
          </div>
        ) : null}

        {insertNotice ? (
          <div role="status" className="flex items-start gap-2 rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-fg">
            <p className="min-w-0 flex-1">{insertNotice}</p>
            <button
              type="button"
              onClick={onDismissInsertNotice}
              aria-label="Cerrar aviso de inserción"
              className="shrink-0 rounded-sm p-0.5 text-fg-muted hover:text-fg"
            >
              <X aria-hidden="true" className="size-3.5" />
            </button>
          </div>
        ) : null}

        {tutor.suggestions.length > 0 ? (
          <div className="flex flex-col gap-1">
            {compactSuggestions ? (
              <button
                type="button"
                onClick={() => setSuggestionsOpen((open) => !open)}
                aria-expanded={suggestionsOpen}
                aria-controls={suggestionsListId}
                className="inline-flex w-fit items-center gap-1 rounded-sm px-1 py-0.5 font-mono text-[11px] text-fg-muted hover:text-fg"
              >
                {suggestionsOpen ? (
                  <ChevronUp aria-hidden="true" className="size-3" />
                ) : (
                  <ChevronDown aria-hidden="true" className="size-3" />
                )}
                Sugerencias ({tutor.suggestions.length})
              </button>
            ) : null}
            <ul
              id={suggestionsListId}
              aria-label="Sugerencias"
              data-testid="tutor-suggestions"
              data-compact={compactSuggestions ? 'true' : 'false'}
              className={`flex flex-wrap ${compactSuggestions ? 'gap-1' : 'gap-1.5'}`}
            >
              {visibleSuggestions.map((suggestion) => (
                <li key={suggestion.id}>
                  <button
                    type="button"
                    onClick={() => tutor.pickSuggestion(suggestion)}
                    disabled={sending}
                    className={`rounded-sm border text-left hover:bg-accent-soft disabled:cursor-not-allowed disabled:opacity-60 ${
                      compactSuggestions ? 'px-1.5 py-0.5 text-[11px] leading-snug' : 'px-2 py-1 text-xs'
                    } ${
                      suggestion.action === 'explain_error'
                        ? 'border-danger/40 text-fg hover:border-danger/70'
                        : 'border-line text-fg hover:border-accent/60'
                    }`}
                  >
                    {suggestion.label}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <form onSubmit={submit} className="flex flex-col gap-1">
          <label htmlFor={inputId} className="sr-only">
            Pregunta al tutor
          </label>
          <div className="flex items-center gap-2">
            <input
              id={inputId}
              type="text"
              value={draft}
              onChange={(event) => setDraft(event.target.value.slice(0, TUTOR_MAX_MESSAGE_LENGTH))}
              maxLength={TUTOR_MAX_MESSAGE_LENGTH}
              aria-describedby={counterId}
              autoComplete="off"
              placeholder="Pregunta al tutor…"
              className="min-w-0 flex-1 rounded-md border border-line bg-surface-sunken px-3 py-2 text-sm text-fg placeholder:text-fg-muted"
            />
            <button
              type="submit"
              disabled={sending || trimmed === ''}
              aria-label="Enviar pregunta"
              className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent text-on-accent hover:bg-accent/85 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <SendHorizontal aria-hidden="true" className="size-4" />
            </button>
          </div>
          <p id={counterId} className="text-right font-mono text-[11px] text-fg-muted" data-testid="tutor-counter">
            {draft.length}/{TUTOR_MAX_MESSAGE_LENGTH}
          </p>
        </form>
      </div>
    </div>
  )
}
