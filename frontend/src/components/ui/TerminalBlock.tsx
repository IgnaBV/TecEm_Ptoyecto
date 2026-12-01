import type { ReactNode } from 'react'

export const DEFAULT_PROMPT = 'user@rootquest:~$'

export type TerminalTone = 'default' | 'muted' | 'success' | 'warning' | 'danger' | 'accent'

export type TerminalLine =
  | { kind: 'command'; command: string; prompt?: string }
  | { kind: 'output'; text: ReactNode; tone?: TerminalTone }

const toneClasses: Record<TerminalTone, string> = {
  default: 'text-fg',
  muted: 'text-fg-muted',
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
  accent: 'text-accent',
}

interface TerminalBlockProps {
  lines: readonly TerminalLine[]
  /** Muestra un cursor decorativo al final. */
  cursor?: boolean
  /** Nombre accesible del bloque. */
  label?: string
  className?: string
}

/** Bloque de terminal de solo lectura: muestra comandos y su salida, nunca ejecuta nada. */
export function TerminalBlock({ lines, cursor = false, label, className = '' }: TerminalBlockProps) {
  return (
    <div
      role="group"
      aria-label={label}
      data-testid="terminal-block"
      className={`overflow-x-auto rounded-md border border-line bg-surface-sunken px-4 py-3 font-mono text-[13px] leading-6 ${className}`}
    >
      {lines.map((line, index) =>
        line.kind === 'command' ? (
          <p key={index} className="break-all whitespace-pre-wrap">
            <span className="text-prompt">{line.prompt ?? DEFAULT_PROMPT}</span>{' '}
            <span className="text-fg">{line.command}</span>
          </p>
        ) : (
          <p key={index} className={`break-words whitespace-pre-wrap ${toneClasses[line.tone ?? 'default']}`}>
            {line.text}
          </p>
        ),
      )}
      {cursor ? (
        <p aria-hidden="true">
          <span className="text-prompt">{DEFAULT_PROMPT}</span>{' '}
          <span className="inline-block h-4 w-2 translate-y-0.5 animate-pulse bg-fg" />
        </p>
      ) : null}
    </div>
  )
}
