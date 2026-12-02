import { Check, Copy, CornerDownLeft } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { setLastCopied } from '../lab/copyBuffer.ts'
import { toSingleLine } from '../lab/sanitize.ts'

/** `buffered`: el portapapeles del navegador falló, pero el comando queda para pegar con clic derecho. */
type CopyState = 'idle' | 'copied' | 'buffered'

interface CommandBlockProps {
  command: string
  /** "Comando" para recomendaciones; "Ejemplo" para ejemplos genéricos. */
  label: 'Comando' | 'Ejemplo'
  /** Solo se pasa si el comando es insertable (`can_insert`). Nunca ejecuta. */
  onInsert?: ((command: string) => void) | undefined
}

const COPY_FEEDBACK_MS = 2000

/** Bloque de comando con "Copiar" y, si procede, "Insertar en terminal". */
export function CommandBlock({ command, label, onInsert }: CommandBlockProps) {
  const text = toSingleLine(command)
  const [copy, setCopy] = useState<CopyState>('idle')
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(
    () => () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    },
    [],
  )

  const showCopy = (state: CopyState) => {
    setCopy(state)
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => setCopy('idle'), COPY_FEEDBACK_MS)
  }

  const copyCommand = async () => {
    // Siempre queda en memoria: si el navegador no deja escribir o leer el portapapeles,
    // el clic derecho en la terminal lo pega igualmente (nunca se ejecuta).
    setLastCopied(text)
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Portapapeles no disponible')
      await navigator.clipboard.writeText(text)
      showCopy('copied')
    } catch {
      showCopy('buffered')
    }
  }

  const isExample = label === 'Ejemplo'

  return (
    <div
      className="mt-2 overflow-hidden rounded-md border border-line bg-surface-sunken"
      data-testid={isExample ? 'tutor-example' : 'tutor-command'}
    >
      <div className="flex items-center justify-between gap-2 border-b border-line px-2.5 py-1">
        <span className="font-mono text-[11px] uppercase tracking-wide text-fg-muted">{label}</span>
        <span role="status" aria-live="polite" className="font-mono text-[11px] text-fg-muted">
          {copy === 'copied' ? 'Copiado' : copy === 'buffered' ? 'Copiado: clic derecho en la terminal para pegar' : ''}
        </span>
      </div>
      <pre className="overflow-x-auto px-2.5 py-1.5 font-mono text-sm text-fg">
        <code>{text}</code>
      </pre>
      <div className="flex flex-wrap gap-1.5 border-t border-line px-2 py-1.5">
        <button
          type="button"
          onClick={() => void copyCommand()}
          aria-label={`Copiar ${isExample ? 'ejemplo' : 'comando'}: ${text}`}
          className="inline-flex items-center gap-1.5 rounded-sm border border-line px-2 py-1 text-xs text-fg hover:border-accent/60 hover:bg-accent-soft"
        >
          {copy === 'copied' ? (
            <Check aria-hidden="true" className="size-3.5 text-success" />
          ) : (
            <Copy aria-hidden="true" className="size-3.5" />
          )}
          Copiar
        </button>
        {onInsert && !isExample ? (
          <button
            type="button"
            onClick={() => onInsert(text)}
            className="inline-flex items-center gap-1.5 rounded-sm bg-accent px-2 py-1 text-xs font-medium text-on-accent hover:bg-accent/85"
          >
            <CornerDownLeft aria-hidden="true" className="size-3.5" />
            Insertar en terminal
          </button>
        ) : null}
      </div>
    </div>
  )
}
