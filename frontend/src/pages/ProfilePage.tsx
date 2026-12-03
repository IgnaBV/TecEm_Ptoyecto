import { LogOut, Pencil, UserRound } from 'lucide-react'
import { useEffect, useId, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Button } from '../components/ui/Button.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { TextField } from '../components/ui/FormField.tsx'
import { ROUTES } from '../config/navigation.ts'
import { normalizeDisplayName, validateDisplayName } from '../features/auth/validation.ts'
import { useAuth } from '../hooks/useAuth.ts'
import { describeAuthError } from '../services/authService.ts'
import type { AuthRole } from '../types/auth.ts'

const ROLE_LABELS: Record<AuthRole, string> = {
  STUDENT: 'Estudiante',
  TEACHER: 'Docente',
  ADMIN: 'Administrador',
}

const DATE_FORMAT = new Intl.DateTimeFormat('es-ES', { dateStyle: 'long', timeStyle: 'short' })

function formatDate(value: string | null): string {
  if (value === null) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : DATE_FORMAT.format(date)
}

/** Perfil (/perfil): nombre visible editable y datos de la cuenta. */
export function ProfilePage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const { refreshProfile, logout } = auth
  const titleId = useId()
  const nameFieldId = useId()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [nameError, setNameError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Datos frescos al entrar (GET /users/me). Un 401 lo gestiona el proveedor.
  useEffect(() => {
    refreshProfile().catch(() => undefined)
  }, [refreshProfile])

  const user = auth.user
  if (user === null) return null

  const startEditing = () => {
    setDraft(user.display_name)
    setNameError(null)
    setSaveError(null)
    setEditing(true)
  }

  const cancelEditing = () => {
    setEditing(false)
    setNameError(null)
    setSaveError(null)
  }

  const onSave = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const error = validateDisplayName(draft)
    setNameError(error)
    setSaveError(null)
    if (error) return
    setSaving(true)
    try {
      await auth.updateDisplayName(normalizeDisplayName(draft))
      setEditing(false)
    } catch (err) {
      setSaveError(describeAuthError(err))
    } finally {
      setSaving(false)
    }
  }

  const onLogout = () => {
    // Se sale de la página protegida antes de cerrar la sesión para no volver a /acceso.
    navigate(ROUTES.home, { replace: true })
    void logout()
  }

  const details: [string, string][] = [
    ['Usuario', user.username],
    ['Correo electrónico', user.email],
    ['Rol', ROLE_LABELS[user.role]],
    ['Fecha de alta', formatDate(user.created_at)],
    ['Último acceso', formatDate(user.last_login_at)],
  ]

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <PageHeader
        titleId={titleId}
        kicker="// cuenta"
        title="Mi perfil"
        description="Tus datos de cuenta. Solo puedes cambiar el nombre visible."
        icon={UserRound}
      />

      <AppWindow title="perfil.exe" className="max-w-2xl" bodyClassName="flex flex-col gap-6 p-5 sm:p-6">
        {editing ? (
          <form noValidate onSubmit={onSave} className="flex flex-col gap-4" aria-label="Editar nombre visible">
            <TextField
              id={nameFieldId}
              label="Nombre visible"
              autoComplete="name"
              autoFocus
              value={draft}
              onChange={(event) => {
                setDraft(event.target.value)
                setNameError(null)
              }}
              error={nameError}
            />
            {saveError ? (
              <p role="alert" className="text-sm text-danger">
                {saveError}
              </p>
            ) : null}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={saving} className="px-4 py-2">
                Guardar
              </Button>
              <Button variant="secondary" onClick={cancelEditing} className="px-4 py-2">
                Cancelar
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="min-w-0">
              <p className="text-sm text-fg-muted">Nombre visible</p>
              <p className="text-lg font-semibold text-fg" data-testid="profile-display-name">
                {user.display_name}
              </p>
            </div>
            <Button variant="secondary" onClick={startEditing} className="px-3 py-2">
              <Pencil aria-hidden="true" className="size-4" />
              Editar nombre
            </Button>
          </div>
        )}

        <dl className="grid gap-4 sm:grid-cols-2">
          {details.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="text-sm text-fg-muted">{label}</dt>
              <dd className="truncate text-sm text-fg">{value}</dd>
            </div>
          ))}
        </dl>

        <div>
          <Button variant="secondary" onClick={onLogout} className="px-4 py-2">
            <LogOut aria-hidden="true" className="size-4" />
            Cerrar sesión
          </Button>
        </div>
      </AppWindow>
    </section>
  )
}
