import { useId, useState, type FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { PasswordField, TextField } from '../components/ui/FormField.tsx'
import { ROUTES } from '../config/navigation.ts'
import { safeNextPath } from '../auth/nextPath.ts'
import {
  normalizeDisplayName,
  normalizeEmail,
  normalizeUsername,
  validateDisplayName,
  validateEmail,
  validateNewPassword,
  validateUsername,
} from '../features/auth/validation.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { describeAuthError } from '../services/authService.ts'

interface RegisterValues {
  displayName: string
  username: string
  email: string
  password: string
  confirmation: string
}

type RegisterErrors = Partial<Record<keyof RegisterValues, string | undefined>>

const EMPTY_VALUES: RegisterValues = { displayName: '', username: '', email: '', password: '', confirmation: '' }

function validateRegister(values: RegisterValues): RegisterErrors {
  const errors: RegisterErrors = {}
  const displayName = validateDisplayName(values.displayName)
  if (displayName) errors.displayName = displayName
  const username = validateUsername(values.username)
  if (username) errors.username = username
  const email = validateEmail(values.email)
  if (email) errors.email = email
  const password = validateNewPassword(values.password, values.username, values.email)
  if (password) errors.password = password
  if (values.confirmation !== values.password) {
    errors.confirmation = 'Las contraseñas no coinciden.'
  }
  return errors
}

/** Registro (/registro): crea la cuenta e inicia sesión de inmediato. */
export function RegisterPage() {
  const auth = useAuth()
  const [params] = useSearchParams()
  const next = safeNextPath(params.get('next'))
  const titleId = useId()
  const [values, setValues] = useState<RegisterValues>(EMPTY_VALUES)
  const [errors, setErrors] = useState<RegisterErrors>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (auth.status === 'authenticated') return <Navigate to={next} replace />

  const update = (field: keyof RegisterValues) => (event: { target: { value: string } }) => {
    const value = event.target.value
    setValues((prev) => ({ ...prev, [field]: value }))
    setErrors((prev) => ({ ...prev, [field]: undefined }))
  }

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submitting) return
    const nextErrors = validateRegister(values)
    setErrors(nextErrors)
    setServerError(null)
    if (Object.keys(nextErrors).length > 0) return

    setSubmitting(true)
    try {
      await auth.register({
        display_name: normalizeDisplayName(values.displayName),
        username: normalizeUsername(values.username),
        email: normalizeEmail(values.email),
        password: values.password,
      })
    } catch (err) {
      setServerError(describeAuthError(err))
      setSubmitting(false)
    }
  }

  return (
    <section
      aria-labelledby={titleId}
      className="mx-auto flex w-full max-w-lg flex-col gap-6 rounded-window border border-line bg-surface-raised p-6 shadow-lg shadow-black/30 sm:p-10"
    >
      <div>
        <p className="font-mono text-xs tracking-wider text-accent uppercase">// nueva cuenta</p>
        <h1 id={titleId} className="mt-1 text-2xl font-bold tracking-tight text-fg">
          Crear cuenta
        </h1>
        <p className="mt-1 text-sm text-fg-muted">Tendrás tu propio laboratorio personal.</p>
      </div>

      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4" aria-label="Crear cuenta">
        <TextField
          label="Nombre visible"
          autoComplete="name"
          value={values.displayName}
          onChange={update('displayName')}
          error={errors.displayName}
        />
        <TextField
          label="Nombre de usuario"
          autoComplete="username"
          hint="De 3 a 30 caracteres: letras minúsculas, números, puntos, guiones y guiones bajos."
          value={values.username}
          onChange={update('username')}
          error={errors.username}
        />
        <TextField
          label="Correo electrónico"
          type="email"
          autoComplete="email"
          value={values.email}
          onChange={update('email')}
          error={errors.email}
        />
        <PasswordField
          label="Contraseña"
          autoComplete="new-password"
          hint="Mínimo 12 caracteres. Puedes usar una frase."
          value={values.password}
          onChange={update('password')}
          error={errors.password}
        />
        <PasswordField
          label="Repite la contraseña"
          autoComplete="new-password"
          value={values.confirmation}
          onChange={update('confirmation')}
          error={errors.confirmation}
        />
        {serverError ? (
          <p role="alert" className="text-sm text-danger">
            {serverError}
          </p>
        ) : null}
        <Button type="submit" disabled={submitting} className="w-full">
          Crear cuenta
        </Button>
      </form>

      <p className="text-sm text-fg-muted">
        ¿Ya tienes una cuenta?{' '}
        <Link to={next === ROUTES.home ? ROUTES.acceso : `${ROUTES.acceso}?next=${encodeURIComponent(next)}`} className="text-accent underline-offset-4 hover:underline">
          Iniciar sesión
        </Link>
      </p>
    </section>
  )
}
