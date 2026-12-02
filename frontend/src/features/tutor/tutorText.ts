import { createElement, type ReactNode } from 'react'
import { sanitize } from '../lab/sanitize.ts'

export interface TutorTextSegment {
  type: 'text' | 'code'
  value: string
}

/**
 * Divide el texto del tutor en trozos de texto plano y de código (`entre
 * comillas invertidas`). Antes se eliminan ESC y caracteres de control
 * (se conservan los saltos de línea). Una comilla invertida sin pareja se
 * deja como texto.
 */
export function splitTutorText(text: string): TutorTextSegment[] {
  const clean = sanitize(text.replace(/\r\n?/g, '\n'))
  const segments: TutorTextSegment[] = []
  const pattern = /`([^`\n]+)`/g
  let last = 0
  for (const match of clean.matchAll(pattern)) {
    const index = match.index
    if (index > last) segments.push({ type: 'text', value: clean.slice(last, index) })
    segments.push({ type: 'code', value: match[1] ?? '' })
    last = index + match[0].length
  }
  if (last < clean.length) segments.push({ type: 'text', value: clean.slice(last) })
  return segments
}

/**
 * Pinta el texto del tutor como nodos de React: texto plano y `<code>`.
 * Nunca interpreta HTML (no usa dangerouslySetInnerHTML): React escapa todo.
 */
export function renderTutorText(text: string): ReactNode[] {
  return splitTutorText(text).map((segment, index) =>
    segment.type === 'code'
      ? createElement(
          'code',
          { key: index, className: 'rounded-sm bg-surface-sunken px-1 py-0.5 font-mono text-[0.85em] text-fg' },
          segment.value,
        )
      : segment.value,
  )
}
