import { Check, GraduationCap, KeyRound, Plus, ShieldCheck, UserPlus, Users, X } from 'lucide-react'
import { useEffect, useId, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { AppWindow } from '../components/ui/AppWindow.tsx'
import { Badge } from '../components/ui/Badge.tsx'
import { Button } from '../components/ui/Button.tsx'
import { Callout } from '../components/ui/Callout.tsx'
import { TextAreaField, TextField } from '../components/ui/FormField.tsx'
import { PageHeader } from '../components/ui/PageHeader.tsx'
import { SkeletonRegion, SkeletonWindow } from '../components/ui/Skeleton.tsx'
import { ROUTES, classPath } from '../config/navigation.ts'
import { useAuth } from '../hooks/useAuth.ts'
import {
  createClass,
  decideTeacherRequest,
  getTeacherStatus,
  joinClass,
  listClasses,
  listTeacherRequests,
  requestTeacher,
} from '../services/classroomService.ts'
import { describeMissionError } from '../services/missionsService.ts'
import type { ClassList, MyTeacherStatus, TeacherRequest } from '../types/classroom.ts'

type LoadState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; classes: ClassList; teacher: MyTeacherStatus; requests: TeacherRequest[] | null }

/** Clases del estudiante y del docente: unirse con código, crear clases y solicitar cuenta docente. */
export function ClasesPage() {
  const titleId = useId()
  const navigate = useNavigate()
  const { user, refreshProfile } = useAuth()
  const isAdmin = user?.role === 'ADMIN'
  const [state, setState] = useState<LoadState>({ status: 'loading' })
  const [token, setToken] = useState(0)

  const [code, setCode] = useState('')
  const [joinPending, setJoinPending] = useState(false)
  const [joinError, setJoinError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [createPending, setCreatePending] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)

  const [requestMessage, setRequestMessage] = useState('')
  const [requestPending, setRequestPending] = useState(false)
  const [requestError, setRequestError] = useState<string | null>(null)
  const [decidingId, setDecidingId] = useState<number | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    Promise.all([
      listClasses(signal),
      getTeacherStatus(signal),
      isAdmin ? listTeacherRequests(signal) : Promise.resolve(null),
    ]).then(
      ([classes, teacher, requests]) => {
        if (!signal.aborted) setState({ status: 'ready', classes, teacher, requests })
      },
      (err: unknown) => {
        if (!signal.aborted) setState({ status: 'error', message: describeMissionError(err) })
      },
    )
    return () => controller.abort()
  }, [token, isAdmin])

  const reload = () => setToken((n) => n + 1)

  const submitJoin = async (event: FormEvent) => {
    event.preventDefault()
    if (!code.trim()) return
    setJoinPending(true)
    setJoinError(null)
    try {
      const joined = await joinClass(code.trim())
      navigate(classPath(joined.id))
    } catch (err) {
      setJoinError(describeMissionError(err))
    } finally {
      setJoinPending(false)
    }
  }

  const submitCreate = async (event: FormEvent) => {
    event.preventDefault()
    setCreatePending(true)
    setCreateError(null)
    try {
      const created = await createClass(name.trim(), description.trim())
      navigate(classPath(created.id))
    } catch (err) {
      setCreateError(describeMissionError(err))
    } finally {
      setCreatePending(false)
    }
  }

  const submitRequest = async (event: FormEvent) => {
    event.preventDefault()
    setRequestPending(true)
    setRequestError(null)
    try {
      const teacher = await requestTeacher(requestMessage.trim())
      setState((prev) => (prev.status === 'ready' ? { ...prev, teacher } : prev))
    } catch (err) {
      setRequestError(describeMissionError(err))
    } finally {
      setRequestPending(false)
    }
  }

  const decide = async (request: TeacherRequest, approve: boolean) => {
    setDecidingId(request.id)
    try {
      const updated = await decideTeacherRequest(request.id, approve)
      setState((prev) =>
        prev.status === 'ready' && prev.requests
          ? { ...prev, requests: prev.requests.map((item) => (item.id === updated.id ? { ...item, ...updated } : item)) }
          : prev,
      )
    } catch (err) {
      setRequestError(describeMissionError(err))
    } finally {
      setDecidingId(null)
    }
  }

  const ready = state.status === 'ready' ? state : null
  const canTeach = ready?.classes.is_teacher ?? false
  const request = ready?.teacher.request ?? null
  const pending = ready?.requests?.filter((item) => item.status === 'pending') ?? []

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-6">
      <PageHeader
        titleId={titleId}
        kicker="// clases"
        title="Clases"
        description="Únete a la clase de tu docente con su código, resuelve sus retos y compite en el ranking de la clase."
        icon={GraduationCap}
      />

      {state.status === 'loading' ? (
        <SkeletonRegion label="Cargando tus clases…" className="grid gap-4 md:grid-cols-2">
          <SkeletonWindow lines={3} />
          <SkeletonWindow lines={3} />
        </SkeletonRegion>
      ) : null}

      {state.status === 'error' ? (
        <Callout
          tone="danger"
          title="No se pudieron cargar tus clases"
          action={
            <Button variant="secondary" size="sm" onClick={reload}>
              Reintentar
            </Button>
          }
        >
          {state.message}
        </Callout>
      ) : null}

      {ready ? (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            <AppWindow title="unirse.sh" bodyClassName="p-5 sm:p-6">
              <form onSubmit={(e) => void submitJoin(e)} className="flex flex-col gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold text-fg">
                  <KeyRound aria-hidden="true" className="size-4 text-accent" />
                  Unirme a una clase
                </h2>
                <TextField
                  label="Código de invitación"
                  value={code}
                  onChange={(e) => setCode(e.target.value.toUpperCase())}
                  placeholder="P. ej. K7Q2M9XA"
                  autoComplete="off"
                  maxLength={20}
                  className="font-mono tracking-widest uppercase"
                  error={joinError}
                />
                <div>
                  <Button type="submit" disabled={joinPending || code.trim().length < 4}>
                    <UserPlus aria-hidden="true" className="size-4" />
                    {joinPending ? 'Uniéndote…' : 'Unirme'}
                  </Button>
                </div>
              </form>
            </AppWindow>

            {canTeach ? (
              <AppWindow title="nueva-clase.sh" bodyClassName="p-5 sm:p-6">
                <form onSubmit={(e) => void submitCreate(e)} className="flex flex-col gap-3">
                  <h2 className="flex items-center gap-2 text-base font-semibold text-fg">
                    <Plus aria-hidden="true" className="size-4 text-accent" />
                    Crear una clase
                  </h2>
                  <TextField
                    label="Nombre"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    minLength={3}
                    maxLength={80}
                    required
                    placeholder="Sistemas Operativos · 2.º B"
                  />
                  <TextAreaField
                    label="Descripción (opcional)"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    maxLength={500}
                    rows={2}
                    error={createError}
                  />
                  <div>
                    <Button type="submit" disabled={createPending || name.trim().length < 3}>
                      {createPending ? 'Creando…' : 'Crear clase'}
                    </Button>
                  </div>
                </form>
              </AppWindow>
            ) : (
              <AppWindow title="docente.sh" bodyClassName="p-5 sm:p-6">
                <div className="flex flex-col gap-3">
                  <h2 className="flex items-center gap-2 text-base font-semibold text-fg">
                    <ShieldCheck aria-hidden="true" className="size-4 text-accent" />
                    ¿Eres docente?
                  </h2>
                  {request?.status === 'pending' ? (
                    <Callout tone="info" title="Solicitud enviada">
                      Un administrador revisará tu solicitud. Cuando la apruebe podrás crear clases y retos.
                    </Callout>
                  ) : request?.status === 'approved' ? (
                    <Callout
                      tone="success"
                      title="Solicitud aprobada"
                      action={
                        <Button size="sm" variant="secondary" onClick={() => void refreshProfile().then(reload)}>
                          Actualizar
                        </Button>
                      }
                    >
                      Ya eres docente. Actualiza para crear tu primera clase.
                    </Callout>
                  ) : (
                    <form onSubmit={(e) => void submitRequest(e)} className="flex flex-col gap-3">
                      {request?.status === 'rejected' ? (
                        <p className="text-sm text-warning">Tu solicitud anterior no fue aprobada.</p>
                      ) : null}
                      <p className="text-sm text-fg-muted">
                        Solicita una cuenta docente para crear clases, diseñar retos y ver la analítica de tus
                        estudiantes. Un administrador la autoriza.
                      </p>
                      <TextAreaField
                        label="Mensaje para el administrador (opcional)"
                        value={requestMessage}
                        onChange={(e) => setRequestMessage(e.target.value)}
                        maxLength={500}
                        rows={2}
                        error={requestError}
                      />
                      <div>
                        <Button type="submit" variant="secondary" disabled={requestPending || request !== null}>
                          {requestPending ? 'Enviando…' : 'Solicitar cuenta docente'}
                        </Button>
                      </div>
                    </form>
                  )}
                </div>
              </AppWindow>
            )}
          </div>

          {ready.requests ? (
            <AppWindow title="solicitudes.admin" bodyClassName="flex flex-col gap-3 p-5 sm:p-6">
              <h2 className="text-base font-semibold text-fg">Solicitudes de cuenta docente</h2>
              {pending.length === 0 ? (
                <p className="text-sm text-fg-muted">No hay solicitudes pendientes.</p>
              ) : (
                <ul className="flex flex-col divide-y divide-line/60">
                  {pending.map((item) => (
                    <li key={item.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-fg">
                          {item.display_name} <span className="font-mono text-xs text-fg-muted">@{item.username}</span>
                        </p>
                        {item.message ? <p className="text-sm break-words text-fg-muted">{item.message}</p> : null}
                      </div>
                      <div className="flex shrink-0 gap-2">
                        <Button size="sm" onClick={() => void decide(item, true)} disabled={decidingId === item.id}>
                          <Check aria-hidden="true" className="size-3.5" />
                          Aprobar
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void decide(item, false)}
                          disabled={decidingId === item.id}
                        >
                          <X aria-hidden="true" className="size-3.5" />
                          Rechazar
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </AppWindow>
          ) : null}

          <div className="flex flex-col gap-3">
            <h2 className="font-mono text-xs tracking-wider text-fg-muted uppercase">Mis clases</h2>
            {ready.classes.items.length === 0 ? (
              <div className="rounded-md border border-dashed border-line bg-surface-sunken/60 p-5 text-sm text-fg-muted">
                {canTeach
                  ? 'Todavía no tienes clases. Crea una y comparte su código con tus estudiantes.'
                  : 'Todavía no estás en ninguna clase. Pide el código a tu docente.'}{' '}
                Mientras tanto, practica en las <Link to={ROUTES.misiones} className="text-accent underline underline-offset-4">misiones</Link>.
              </div>
            ) : (
              <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {ready.classes.items.map((item) => (
                  <li key={item.id}>
                    <Link to={classPath(item.id)} className="block h-full rounded-lg focus-visible:outline-2 focus-visible:outline-accent">
                      <AppWindow
                        as="div"
                        title={item.role === 'teacher' ? 'clase.admin' : 'clase.exe'}
                        interactive
                        className="h-full"
                        bodyClassName="flex flex-col gap-2 p-5"
                      >
                        <div className="flex flex-wrap gap-2">
                          <Badge tone={item.role === 'teacher' ? 'accent' : 'neutral'}>
                            {item.role === 'teacher' ? 'Docente' : 'Estudiante'}
                          </Badge>
                          {item.status === 'archived' ? <Badge tone="warning">Archivada</Badge> : null}
                        </div>
                        <h3 className="text-base font-semibold text-fg">{item.name}</h3>
                        {item.description ? <p className="line-clamp-2 text-sm text-fg-muted">{item.description}</p> : null}
                        <p className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs text-fg-muted">
                          <span className="inline-flex items-center gap-1">
                            <Users aria-hidden="true" className="size-3.5" />
                            {item.members} estudiantes
                          </span>
                          <span>{item.challenges} retos</span>
                          {item.invite_code ? <span className="text-accent">{item.invite_code}</span> : null}
                        </p>
                        {item.role === 'student' ? (
                          <p className="text-xs text-fg-muted">Docente: {item.teacher_name}</p>
                        ) : null}
                      </AppWindow>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      ) : null}
    </section>
  )
}
