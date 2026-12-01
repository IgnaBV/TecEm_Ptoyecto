import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'

export type ButtonVariant = 'primary' | 'secondary'

const base =
  'inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60'

const variants: Record<ButtonVariant, string> = {
  primary: 'bg-accent text-on-accent hover:bg-accent/85',
  secondary: 'border border-line bg-transparent text-fg hover:border-accent/60 hover:bg-accent-soft',
}

interface CommonProps {
  variant?: ButtonVariant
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
  }

export type ButtonProps = LinkButtonProps | NativeButtonProps

export function Button(props: ButtonProps) {
  const classes = `${base} ${variants[props.variant ?? 'primary']} ${props.className ?? ''}`

  if (props.to !== undefined) {
    return (
      <Link to={props.to} className={classes}>
        {props.children}
      </Link>
    )
  }

  const { variant: _variant, className: _className, children, type = 'button', to: _to, ...rest } = props
  return (
    <button type={type} className={classes} {...rest}>
      {children}
    </button>
  )
}
