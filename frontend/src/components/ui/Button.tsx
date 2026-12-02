import { LoaderCircle } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'

/**
 * Reglas de diseño de los botones (docs/design/visual-guide.md, Fase 10):
 * - Una sola acción `primary` por bloque; el resto `secondary` o `ghost`.
 * - `danger` solo para acciones destructivas.
 * - Altura mínima de 40 px (44 px en pantallas táctiles).
 * - Estados visibles: hover (brillo), pulsado (escala), foco (anillo de acento),
 *   deshabilitado (opacidad) y cargando (spinner + `aria-busy`).
 */
export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
export type ButtonSize = 'sm' | 'md' | 'lg'

const base =
  'relative inline-flex min-h-10 select-none items-center justify-center gap-2 rounded-md text-sm font-medium transition-[background-color,border-color,box-shadow,transform,opacity] duration-200 ease-out active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-55 disabled:active:scale-100 pointer-coarse:min-h-11'

const variants: Record<ButtonVariant, string> = {
  primary:
    'bg-accent text-on-accent shadow-[0_6px_20px_-8px_rgb(204_148_123/0.7)] hover:bg-accent/90 hover:shadow-[0_10px_30px_-8px_rgb(204_148_123/0.9)]',
  secondary: 'glass border border-line text-fg hover:border-accent/60 hover:bg-accent-soft',
  ghost: 'bg-transparent text-fg-muted hover:bg-surface-overlay/60 hover:text-fg',
  danger: 'border border-danger/50 bg-danger/10 text-danger hover:border-danger hover:bg-danger/20',
}

const sizes: Record<ButtonSize, string> = {
  sm: 'px-3 py-1.5 text-xs',
  md: 'px-4 py-2.5',
  lg: 'px-6 py-3 text-base',
}

interface CommonProps {
  variant?: ButtonVariant
  size?: ButtonSize
  className?: string
  children: ReactNode
}

type LinkButtonProps = CommonProps & {
  /** Si se indica, el botón navega a esa ruta interna (se renderiza como Link). */
  to: string
}

type NativeButtonProps = CommonProps &
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'className' | 'children'> & {
    to?: undefined
    /** Muestra un spinner, marca `aria-busy` y deshabilita el botón. */
    loading?: boolean
  }

export type ButtonProps = LinkButtonProps | NativeButtonProps

/** Si el llamador fija el relleno con className, se respeta y no se añade el del tamaño. */
function paddingFor(size: ButtonSize, className: string): string {
  return /(^|\s)(px|py|p)-/.test(className) ? '' : sizes[size]
}

function buttonClasses(variant: ButtonVariant = 'primary', size: ButtonSize = 'md', className = ''): string {
  return `${base} ${variants[variant]} ${paddingFor(size, className)} ${className}`.replace(/\s+/g, ' ').trim()
}

export function Button(props: ButtonProps) {
  const classes = buttonClasses(props.variant, props.size, props.className ?? '')

  if (props.to !== undefined) {
    return (
      <Link to={props.to} className={classes}>
        {props.children}
      </Link>
    )
  }

  const {
    variant: _variant,
    size: _size,
    className: _className,
    children,
    type = 'button',
    to: _to,
    loading = false,
    disabled,
    ...rest
  } = props
  return (
    <button type={type} className={classes} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>
      {loading ? <LoaderCircle aria-hidden="true" className="size-4 animate-spin" /> : null}
      {children}
    </button>
  )
}
