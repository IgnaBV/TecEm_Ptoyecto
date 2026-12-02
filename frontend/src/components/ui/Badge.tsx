interface BadgeProps {
  children: string
  /**
   * `accent` para avisos destacados; `neutral` para metadatos.
   * `success`/`warning`/`danger` solo para estados (nunca como decoración).
   */
  tone?: 'accent' | 'neutral' | 'success' | 'warning' | 'danger'
}

const tones = {
  accent: 'border-accent/40 bg-accent-soft text-accent',
  neutral: 'border-line bg-surface-overlay/50 text-fg-muted',
  success: 'border-success/40 bg-success/10 text-success',
  warning: 'border-warning/40 bg-warning/10 text-warning',
  danger: 'border-danger/40 bg-danger/10 text-danger',
} as const

/** Píldora pequeña en mono para estados o metadatos. */
export function Badge({ children, tone = 'neutral' }: BadgeProps) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] ${tones[tone]}`}>
      {children}
    </span>
  )
}
