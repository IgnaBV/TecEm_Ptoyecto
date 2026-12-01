interface KickerProps {
  children: string
  className?: string
}

/** Etiqueta mono pequeña sobre los títulos (`// 01 · TEMAS`). */
export function Kicker({ children, className = '' }: KickerProps) {
  return <p className={`font-mono text-xs tracking-wider text-accent uppercase ${className}`}>{children}</p>
}
