interface BadgeProps {
  children: string
  /** `accent` para avisos destacados; `neutral` para metadatos. */
  tone?: 'accent' | 'neutral'
}

const tones = {
  accent: 'border-accent/40 bg-accent-soft text-accent',
  neutral: 'border-line bg-surface-overlay/50 text-fg-muted',
} as const

/** Píldora pequeña en mono para estados o metadatos. */
export function Badge({ children, tone = 'neutral' }: BadgeProps) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] ${tones[tone]}`}>
      {children}
    </span>
  )
}
