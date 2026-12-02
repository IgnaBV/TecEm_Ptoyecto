import { BrandLogo } from '../../components/BrandLogo.tsx'

/** Hexágono con el prompt de terminal: el motivo visual del acceso. */
function PromptHexagon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 96 96" className="size-20 text-accent" fill="none">
      <polygon points="48,4 88,26 88,70 48,92 8,70 8,26" stroke="currentColor" strokeWidth="2" fill="var(--color-accent-soft)" />
      <text
        x="48"
        y="58"
        textAnchor="middle"
        fill="currentColor"
        fontFamily="var(--font-mono)"
        fontSize="26"
        fontWeight="700"
      >
        {'>_'}
      </text>
    </svg>
  )
}

/**
 * Panel de marca de la tarjeta de acceso. En móvil solo queda el logotipo arriba;
 * en escritorio muestra el fondo de rejilla, el hexágono y el claim.
 */
export function AuthBrandPanel() {
  return (
    <div className="auth-grid relative flex flex-col justify-between gap-8 border-b border-line bg-surface-sunken p-6 sm:p-8 md:border-r md:border-b-0 md:p-10">
      <BrandLogo />
      <div className="hidden flex-col gap-6 md:flex">
        <PromptHexagon />
        <div className="flex flex-col gap-3">
          <h2 className="text-3xl leading-tight font-bold tracking-tight text-fg">Domina tu sistema.</h2>
          <p className="max-w-sm text-base text-fg-muted">
            Aprende mediante la práctica. Supera retos y desarrolla nuevas habilidades.
          </p>
        </div>
      </div>
      <p className="hidden font-mono text-xs tracking-wider text-accent md:block">LEARN · PRACTICE · EVOLVE</p>
    </div>
  )
}
