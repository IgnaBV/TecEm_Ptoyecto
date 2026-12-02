interface LogoMarkProps {
  className?: string
  /** Anima el cursor del prompt (pantalla de carga). */
  animated?: boolean
}

/**
 * Marca de RootQuest: un escudo hexagonal (la "raíz" del sistema) con el prompt `>_`.
 * Solo usa el color de acento y el de superficie. Decorativa: siempre `aria-hidden`.
 */
export function LogoMark({ className = 'size-8', animated = false }: LogoMarkProps) {
  return (
    <svg viewBox="0 0 48 48" fill="none" aria-hidden="true" className={className}>
      <path
        d="M24 2.5 43 13.25v21.5L24 45.5 5 34.75v-21.5L24 2.5Z"
        fill="var(--color-accent)"
        stroke="var(--color-accent)"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M24 7.5 38.6 15.75v16.5L24 40.5 9.4 32.25v-16.5L24 7.5Z"
        fill="var(--color-surface)"
        opacity="0.92"
      />
      <path d="m15.5 19 6 5-6 5" stroke="var(--color-accent)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <path
        d="M24.5 30h8"
        stroke="var(--color-fg)"
        strokeWidth="3"
        strokeLinecap="round"
        className={animated ? 'animate-blink' : undefined}
      />
    </svg>
  )
}

export function BrandLogo() {
  return (
    <span className="group/logo flex items-center gap-2.5">
      <span className="flex size-9 items-center justify-center transition-transform duration-300 group-hover/logo:rotate-[-8deg] group-hover/logo:scale-105">
        <LogoMark className="size-9 drop-shadow-[0_4px_14px_rgb(204_148_123/0.45)]" />
      </span>
      <span className="text-lg font-bold tracking-tight text-fg">
        Root<span className="text-accent">Quest</span>
      </span>
    </span>
  )
}
