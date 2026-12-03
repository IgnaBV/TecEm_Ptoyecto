import { useCallback, useEffect, useRef, useState } from 'react'
import { clearLastCopied } from '../features/lab/copyBuffer.ts'
import { getFilesystem, getHistory, getSession } from '../services/labService.ts'
import {
  ATTEMPT_NOT_ACTIVE_MESSAGE,
  abandonAttempt,
  describeMissionError,
  executeMissionCommand,
  getActiveAttempt,
  isAssistanceConfirmationRequiredError,
  isAttemptNotActiveError,
  requestHint,
  restartAttempt,
  validateAttempt,
} from '../services/missionsService.ts'
import type { LabCredentials, LabExecuteResponse, LabFilesystem } from '../types/lab.ts'
import type { AttemptView, CompletionSummary } from '../types/missions.ts'
import { LabExecuteError, type LabConnection } from './useLabSession.ts'

export type MissionLoadStatus = 'loading' | 'ready' | 'empty' | 'error'
export type MissionValidationStatus = 'idle' | 'checking' | 'error'

export interface MissionAttemptApi {
  status: MissionLoadStatus
  loadError: string | null
  /** Intento activo (o el último conocido). */
  attempt: AttemptView | null
  /** Directorio y prompt del entorno de la misión. */
  currentDirectory: string | null
  promptPath: string | null
  connection: LabConnection
  connectionError: string | null
  /** Cambia cuando la terminal debe empezar de cero (entorno nuevo o reinicio). */
  epoch: number
  filesystem: LabFilesystem | null
  history: readonly string[]
  running: boolean
  validation: MissionValidationStatus
  validationError: string | null
  /** Resumen de finalización: solo existe tras una validación con `completed=true`. */
  summary: CompletionSummary | null
  dismissSummary: () => void
  /** Error de pista, reinicio o abandono (texto en español). */
  actionError: string | null
  clearActionError: () => void
  hintPending: boolean
  /** El backend pide confirmar la ayuda antes de dar la pista (409 `assistance_confirmation_required`). */
  hintConfirmationRequired: boolean
  dismissHintConfirmation: () => void
  restartPending: boolean
  abandonPending: boolean
  reload: () => void
  /** Vuelve a pedir el intento sin mostrar el estado de carga. */
  refreshAttempt: () => Promise<void>
  /** Vuelve a validar el intento (p. ej. tras un error de validación). */
  validate: () => void
  execute: (command: string) => Promise<LabExecuteResponse>
  /** Pide la siguiente pista. Con `acceptAssistance` confirma la ayuda sobre la misión. */
  requestHint: (acceptAssistance?: boolean) => Promise<void>
  restart: () => Promise<boolean>
  abandon: () => Promise<boolean>
  getCredentials: () => LabCredentials | null
}

const NOT_ACTIVE_MESSAGE = 'Esta misión ya no está activa. Vuelve a misiones para empezar otra.'

/**
 * Estado de la misión activa: intento, entorno (cookie, sin X-Lab-Token), terminal,
 * explorador, validación y acciones. La finalización, el XP y los logros siempre
 * vienen del backend; aquí solo se muestran.
 */
export function useMissionAttempt(): MissionAttemptApi {
  const [status, setStatus] = useState<MissionLoadStatus>('loading')
  const [loadError, setLoadError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState<AttemptView | null>(null)
  const [session, setSession] = useState<{ currentDirectory: string; promptPath: string } | null>(null)
  const [connection, setConnection] = useState<LabConnection>('connecting')
  const [connectionError, setConnectionError] = useState<string | null>(null)
  const [epoch, setEpoch] = useState(0)
  const [filesystem, setFilesystem] = useState<LabFilesystem | null>(null)
  const [history, setHistory] = useState<readonly string[]>([])
  const [running, setRunning] = useState(false)
  const [validation, setValidation] = useState<MissionValidationStatus>('idle')
  const [validationError, setValidationError] = useState<string | null>(null)
  const [summary, setSummary] = useState<CompletionSummary | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [hintPending, setHintPending] = useState(false)
  const [hintConfirmationRequired, setHintConfirmationRequired] = useState(false)
  const [restartPending, setRestartPending] = useState(false)
  const [abandonPending, setAbandonPending] = useState(false)
  const [loadToken, setLoadToken] = useState(0)

  const attemptRef = useRef<AttemptView | null>(null)
  const credentialsRef = useRef<LabCredentials | null>(null)
  const environmentRef = useRef<string | null>(null)
  const runningRef = useRef(false)
  const validatingRef = useRef(false)
  const hintRef = useRef(false)
  const restartRef = useRef(false)
  const abandonRef = useRef(false)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const commitAttempt = useCallback((next: AttemptView | null) => {
    attemptRef.current = next
    setAttempt(next)
  }, [])

  /**
   * Carga explorador, historial y directorio de un entorno de misión.
   * Un entorno nuevo (o `restart`) abre una época nueva de la terminal. La época se
   * incrementa en el mismo bloque que `setSession`, así `promptPath` y la época llegan
   * juntas: el efecto de la terminal solo arranca cuando ya hay prompt.
   */
  const adoptEnvironment = useCallback(
    async (view: AttemptView, signal?: AbortSignal, options: { restart?: boolean } = {}) => {
      const environmentId = view.environment_id
      if (environmentId === null) {
        credentialsRef.current = null
        setConnection('offline')
        setConnectionError('El entorno de esta misión ya no está disponible.')
        return
      }
      const credentials: LabCredentials = { sessionId: environmentId, token: null }
      credentialsRef.current = credentials
      const startsEpoch = options.restart === true || environmentRef.current !== environmentId
      if (startsEpoch) {
        setFilesystem(null)
        setHistory([])
        clearLastCopied()
      }

      const [state, fs, past] = await Promise.allSettled([
        getSession(credentials, signal),
        getFilesystem(credentials, signal),
        getHistory(credentials, { limit: 50 }, signal),
      ])
      if (signal?.aborted || !mountedRef.current || credentialsRef.current !== credentials) return

      if (state.status === 'fulfilled') {
        // Solo con sesión confirmada se marca el entorno: si falla, el siguiente intento vuelve a empezar.
        if (startsEpoch) environmentRef.current = environmentId
        setSession({ currentDirectory: state.value.current_directory, promptPath: state.value.prompt_path })
        if (startsEpoch) setEpoch((n) => n + 1)
      }
    if (fs.status === 'fulfilled') setFilesystem(fs.value)
    if (past.status === 'fulfilled') setHistory(past.value.items.map((item) => item.raw_input).reverse())

    const failure = state.status === 'rejected' ? state : fs.status === 'rejected' ? fs : null
      if (failure) {
        setConnection('offline')
        setConnectionError(describeMissionError(failure.reason))
      } else {
        setConnection('online')
        setConnectionError(null)
      }
    },
    [],
  )

  /** GET /missions/active: aplica el intento (o su ausencia) al estado. Lanza si falla la red. */
  const fetchActive = useCallback(
    async (signal?: AbortSignal) => {
      const current = await getActiveAttempt(signal)
      if (signal?.aborted || !mountedRef.current) return
      if (current === null) {
        credentialsRef.current = null
        environmentRef.current = null
        commitAttempt(null)
        setStatus('empty')
        setLoadError(null)
        return
      }
      commitAttempt(current)
      setStatus('ready')
      setLoadError(null)
      await adoptEnvironment(current, signal)
    },
    [adoptEnvironment, commitAttempt],
  )

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const load = async () => {
      await fetchActive(signal)
    }
    load().catch((err: unknown) => {
      if (signal.aborted || !mountedRef.current) return
      setStatus('error')
      setLoadError(describeMissionError(err))
    })
    return () => controller.abort()
  }, [fetchActive, loadToken])

  const reload = useCallback(() => {
    setStatus('loading')
    setLoadToken((n) => n + 1)
  }, [])

  const refreshAttempt = useCallback(async () => {
    try {
      await fetchActive()
    } catch (err) {
      if (!mountedRef.current) return
      setConnection('offline')
      setConnectionError(describeMissionError(err))
    }
  }, [fetchActive])

  const refreshFilesystem = useCallback(async () => {
    const credentials = credentialsRef.current
    if (!credentials) return
    try {
      const data = await getFilesystem(credentials)
      if (mountedRef.current && credentialsRef.current === credentials) setFilesystem(data)
    } catch {
      // El explorador conserva el último árbol conocido; la terminal informa de los fallos.
    }
  }, [])

  /** POST …/validate. Una sola validación en vuelo; el resumen solo llega con `completed`. */
  const validate = useCallback(async () => {
    const current = attemptRef.current
    if (!current || current.status !== 'active' || validatingRef.current) return
    validatingRef.current = true
    setValidation('checking')
    setValidationError(null)
    const attemptId = current.attempt_id
    try {
      const result = await validateAttempt(attemptId)
      if (!mountedRef.current || attemptRef.current?.attempt_id !== attemptId) return
      const base = attemptRef.current
      if (!base) return
      commitAttempt({
        ...base,
        status: result.completed ? 'completed' : base.status,
        objectives: result.objectives,
        objectives_completed: result.objectives_completed,
        objectives_total: result.objectives_total,
      })
      if (result.completed && result.summary) setSummary(result.summary)
      setValidation('idle')
    } catch (err) {
      if (!mountedRef.current) return
      if (isAttemptNotActiveError(err)) {
        setValidation('idle')
        void refreshAttempt()
      } else {
        setValidation('error')
        setValidationError(describeMissionError(err))
      }
    } finally {
      validatingRef.current = false
    }
  }, [commitAttempt, refreshAttempt])

  // Validación automática: cuando todos los objetivos se cumplen (tras ejecutar o al recuperar el intento).
  // La guarda `validatingRef` evita validaciones duplicadas.
  const allObjectivesMet =
    attempt !== null && attempt.status === 'active' && attempt.objectives_total > 0 &&
    attempt.objectives_completed === attempt.objectives_total
  useEffect(() => {
    if (status === 'ready' && allObjectivesMet) void validate()
  }, [status, allObjectivesMet, validate])

  const execute = useCallback(
    async (command: string): Promise<LabExecuteResponse> => {
      if (runningRef.current) throw new LabExecuteError('busy', 'Ya hay un comando en ejecución.')
      const current = attemptRef.current
      const credentials = credentialsRef.current
      if (!current || current.status !== 'active' || credentials === null) {
        throw new LabExecuteError('failed', NOT_ACTIVE_MESSAGE)
      }

      runningRef.current = true
      setRunning(true)
      try {
        const result = await executeMissionCommand(current.attempt_id, command)
        if (!mountedRef.current) return result.execution
        setConnection('online')
        setConnectionError(null)
        const base = attemptRef.current
        if (base && base.attempt_id === current.attempt_id) {
          commitAttempt({
            ...base,
            objectives: result.objectives,
            objectives_completed: result.objectives_completed,
            objectives_total: result.objectives_total,
          })
        }
        setSession({
          currentDirectory: result.execution.current_directory,
          promptPath: result.execution.prompt_path,
        })
        if (result.execution.status !== 'empty' && command.trim() !== '') {
          setHistory((items) => [...items, command])
        }
        if (result.execution.filesystem_changed) await refreshFilesystem()
        return result.execution
      } catch (err) {
        if (isAttemptNotActiveError(err)) {
          void refreshAttempt()
          throw new LabExecuteError('failed', NOT_ACTIVE_MESSAGE, { cause: err })
        }
        const message = describeMissionError(err)
        if (mountedRef.current) {
          setConnection('offline')
          setConnectionError(message)
        }
        throw new LabExecuteError('failed', message, { cause: err })
      } finally {
        runningRef.current = false
        if (mountedRef.current) setRunning(false)
      }
    },
    [commitAttempt, refreshAttempt, refreshFilesystem],
  )

  const requestHintAction = useCallback(
    async (acceptAssistance: boolean = false) => {
      const current = attemptRef.current
      if (!current || current.status !== 'active' || hintRef.current) return
      hintRef.current = true
      setHintPending(true)
      setActionError(null)
      try {
        const result = await requestHint(current.attempt_id, { acceptAssistance })
        if (!mountedRef.current) return
        setHintConfirmationRequired(false)
        const base = attemptRef.current
        if (base && base.attempt_id === current.attempt_id) {
          commitAttempt({ ...base, hints_revealed: result.hints_revealed, hints_total: result.hints_total })
        }
        // Aceptar la ayuda cambia la elegibilidad por autonomía: se vuelve a pedir el intento.
        if (acceptAssistance) void refreshAttempt()
      } catch (err) {
        if (!mountedRef.current) return
        if (isAssistanceConfirmationRequiredError(err)) {
          setHintConfirmationRequired(true)
        } else if (isAttemptNotActiveError(err)) {
          setActionError(ATTEMPT_NOT_ACTIVE_MESSAGE)
          void refreshAttempt()
        } else {
          setActionError(describeMissionError(err))
        }
      } finally {
        hintRef.current = false
        if (mountedRef.current) setHintPending(false)
      }
    },
    [commitAttempt, refreshAttempt],
  )

  const dismissHintConfirmation = useCallback(() => setHintConfirmationRequired(false), [])

  const restart = useCallback(async () => {
    const current = attemptRef.current
    if (!current || current.status !== 'active' || restartRef.current) return false
    restartRef.current = true
    setRestartPending(true)
    setActionError(null)
    try {
      const view = await restartAttempt(current.attempt_id)
      if (!mountedRef.current) return false
      commitAttempt(view)
      // Mismo entorno, estado inicial: la terminal empieza de cero (nueva época tras la sesión) y el explorador se recarga.
      setValidation('idle')
      setValidationError(null)
      await adoptEnvironment(view, undefined, { restart: true })
      return true
    } catch (err) {
      if (mountedRef.current) {
        setActionError(describeMissionError(err))
        if (isAttemptNotActiveError(err)) void refreshAttempt()
      }
      return false
    } finally {
      restartRef.current = false
      if (mountedRef.current) setRestartPending(false)
    }
  }, [adoptEnvironment, commitAttempt, refreshAttempt])

  const abandon = useCallback(async () => {
    const current = attemptRef.current
    if (!current || abandonRef.current) return false
    abandonRef.current = true
    setAbandonPending(true)
    setActionError(null)
    try {
      await abandonAttempt(current.attempt_id)
      if (mountedRef.current) commitAttempt({ ...current, status: 'abandoned' })
      return true
    } catch (err) {
      if (mountedRef.current) setActionError(describeMissionError(err))
      return false
    } finally {
      abandonRef.current = false
      if (mountedRef.current) setAbandonPending(false)
    }
  }, [commitAttempt])

  const dismissSummary = useCallback(() => setSummary(null), [])
  const clearActionError = useCallback(() => setActionError(null), [])
  const getCredentials = useCallback(() => credentialsRef.current, [])

  return {
    status,
    loadError,
    attempt,
    currentDirectory: session?.currentDirectory ?? null,
    promptPath: session?.promptPath ?? null,
    connection,
    connectionError,
    epoch,
    filesystem,
    history,
    running,
    validation,
    validationError,
    summary,
    dismissSummary,
    actionError,
    clearActionError,
    hintPending,
    hintConfirmationRequired,
    dismissHintConfirmation,
    restartPending,
    abandonPending,
    reload,
    refreshAttempt,
    validate: () => void validate(),
    execute,
    requestHint: requestHintAction,
    restart,
    abandon,
    getCredentials,
  }
}

