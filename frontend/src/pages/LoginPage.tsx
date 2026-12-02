import { X } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router'
import { Button } from '../components/ui/Button.tsx'
import { PasswordField, TextField } from '../components/ui/FormField.tsx'
import { ROUTES } from '../config/navigation.ts'
import { DEFAULT_AFTER_LOGIN, safeNextPath } from '../auth/nextPath.ts'
import { AuthBrandPanel } from '../features/auth/AuthBrandPanel.tsx'
import { validateEmail, normalizeEmail } from '../features/auth/validation.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { describeAuthError } from '../services/authService.ts'

interface LoginErrors {
  email?: string | undefined
  password?: string | undefined
}

/** Acceso (/acceso): tarjeta dividida con la marca y el formulario de inicio de sesión. */
export function LoginPage() {
  const auth = useAuth()
  const [params] = useSearchParams()
  const next = safeNextPath(params.get('next'))
  const titleId = useId()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<LoginErrors>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  if (auth.status === 'authenticated') return <Navigate to={next} replace />

  const registerPath = next === DEFAULT_AFTER_LOGIN ? ROUTES.registro : `${ROUTES.registro}?next=${encodeURIComponent(next)}`

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submitting) return
    const nextErrors: LoginErrors = {
      email: validateEmail(email) ?? undefined,
      password: password === '' ? 'Escribe tu contraseña.' : undefined,
    }
    setErrors(nextErrors)
    setServerError(null)
    if (nextErrors.email || nextErrors.password) return

    setSubmitting(true)
    try {
      // Al iniciar sesión, el estado de la cuenta cambia y la página redirige a `next`.
      await auth.login({ email: normalizeEmail(email), password })
    } catch (err) {
      setServerError(describeAuthError(err))
      setSubmitting(false)
    }
  }

  return (
    <section
      aria-labelledby={titleId}
      className="overflow-hidden rounded-window border border-line bg-surface-raised shadow-lg shadow-black/30 md:grid md:grid-cols-2"
    >
      <AuthBrandPanel />
      <div className="flex flex-col gap-6 p-6 sm:p-10">
        <div>
          <h1 id={titleId} className="text-2xl font-bold tracking-tight text-fg">
            Bienvenido de nuevo
          </h1>
          <p className="mt-1 text-sm text-fg-muted">Continúa tu aprendizaje en RootQuest.</p>
        </div>

        {auth.sessionExpired ? (
          <div
            role="status"
            className="flex items-start justify-between gap-3 rounded-md border border-accent/40 bg-accent-soft px-4 py-3 text-sm text-fg"
          >
            <p>Tu sesión ha caducado. Vuelve a iniciar sesión.</p>
            <button
              type="button"
              onClick={auth.dismissSessionExpired}
              aria-label="Cerrar aviso"
              className="rounded-sm p-0.5 text-fg-muted hover:text-fg"
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          </div>
        ) : null}

        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4" aria-label="Iniciar sesión">
          <TextField
            label="Correo electrónico"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value)
              setErrors((prev) => ({ ...prev, email: undefined }))
            }}
            error={errors.email}
          />
          <PasswordField
            label="Contraseña"
            autoComplete="current-password"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value)
              setErrors((prev) => ({ ...prev, password: undefined }))
            }}
            error={errors.password}
          />
          {serverError ? (
            <p role="alert" className="text-sm text-danger">
              {serverError}
            </p>
          ) : null}
          <Button type="submit" disabled={submitting} className="w-full">
            Iniciar sesión
          </Button>
        </form>

        <div className="flex flex-col gap-3 text-sm text-fg-muted">
          <p>
            ¿No tienes una cuenta?{' '}
            <Link to={registerPath} className="text-accent underline-offset-4 hover:underline">
              Crear cuenta
            </Link>
          </p>
          <p>
            <Link to={ROUTES.laboratorio} className="text-accent underline-offset-4 hover:underline">
              Seguir como invitado
            </Link>
          </p>
        </div>
      </div>
    </section>
  )
}
