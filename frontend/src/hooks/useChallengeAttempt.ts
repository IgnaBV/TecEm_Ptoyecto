import { useCallback, useEffect, useRef, useState } from 'react'
import { clearLastCopied } from '../features/lab/copyBuffer.ts'
import {
  abandonChallenge,
  apiErrorCode,
  executeChallengeCommand,
  getChallengeAttempt,
  requestChallengeHint,
  validateChallenge,
} from '../services/classroomService.ts'
import { getFilesystem, getHistory, getSession } from '../services/labService.ts'
import { describeMissionError } from '../services/missionsService.ts'
import type { ChallengeAttempt, ChallengeAward } from '../types/classroom.ts'
import type { LabCredentials, LabExecuteResponse, LabFilesystem } from '../types/lab.ts'
import { LabExecuteError, type LabConnection } from './useLabSession.ts'

export type ChallengeLoadStatus = 'loading' | 'ready' | 'error'

export interface ChallengeAttemptApi {
  status: ChallengeLoadStatus
  loadError: string | null
  attempt: ChallengeAttempt | null
  currentDirectory: string | null
  promptPath: string | null
  connection: LabConnection
  connectionError: string | null
  epoch: number
  filesystem: LabFilesystem | null
  history: readonly string[]
  running: boolean
  validating: boolean
  actionError: string | null
  /** Resultado de la finalización (solo tras completar el reto). */
  award: ChallengeAward | null
  completedNow: boolean
  dismissCompletion: () => void
  hintPending: boolean
  reload: () => void
  refreshAttempt: () => Promise<void>
  execute: (command: string) => Promise<LabExecuteResponse>
  requestHint: () => Promise<void>
  validate: () => Promise<void>
  abandon: () => Promise<boolean>
  getCredentials: () => LabCredentials | null
}

const NOT_ACTIVE = 'Este intento ya no está activo.'

/**
 * Intento de un reto de clase: entorno propio (cookie, sin X-Lab-Token), terminal,
 * explorador, pistas y validación. Los puntos siempre los calcula el backend.
 */
export function useChallengeAttempt(attemptId: string | null): ChallengeAttemptApi {
  const [status, setStatus] = useState<ChallengeLoadStatus>('loading')
  const [loadError, setLoadError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState<ChallengeAttempt | null>(null)
  const [session, setSession] = useState<{ currentDirectory: string; promptPath: string } | null>(null)
  const [connection, setConnection] = useState<LabConnection>('connecting')
  const [connectionError, setConnectionError] = useState<string | null>(null)
  const [epoch, setEpoch] = useState(0)
  const [filesystem, setFilesystem] = useState<LabFilesystem | null>(null)
  const [history, setHistory] = useState<readonly string[]>([])
  const [running, setRunning] = useState(false)
  const [validating, setValidating] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [award, setAward] = useState<ChallengeAward | null>(null)
  const [completedNow, setCompletedNow] = useState(false)
  const [hintPending, setHintPending] = useState(false)
  const [loadToken, setLoadToken] = useState(0)

  const attemptRef = useRef<ChallengeAttempt | null>(null)
  const credentialsRef = useRef<LabCredentials | null>(null)
  const environmentRef = useRef<string | null>(null)
  const runningRef = useRef(false)
  const validatingRef = useRef(false)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const commit = useCallback((next: ChallengeAttempt | null) => {
    attemptRef.current = next
    setAttempt(next)
  }, [])

  const adoptEnvironment = useCallback(async (view: ChallengeAttempt, signal?: AbortSignal) => {
    const environmentId = view.status === 'active' ? view.lab_session_id : null
    if (environmentId === null) {
      credentialsRef.current = null
      setConnection('offline')
      setConnectionError(view.status === 'active' ? 'El entorno del reto no está disponible.' : null)
      return
    }
    const credentials: LabCredentials = { sessionId: environmentId, token: null }
    credentialsRef.current = credentials
    const startsEpoch = environmentRef.current !== environmentId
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
  }, [])

  const fetchAttempt = useCallback(
    async (signal?: AbortSignal) => {
      if (!attemptId) throw new Error('Falta el intento.')
      const view = await getChallengeAttempt(attemptId, signal)
      if (signal?.aborted || !mountedRef.current) return
      commit(view)
      setStatus('ready')
      setLoadError(null)
      await adoptEnvironment(view, signal)
    },
    [attemptId, adoptEnvironment, commit],
  )

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    fetchAttempt(signal).catch((err: unknown) => {
      if (signal.aborted || !mountedRef.current) return
      setStatus('error')
      setLoadError(describeMissionError(err))
    })
    return () => controller.abort()
  }, [fetchAttempt, loadToken])

  const reload = useCallback(() => {
    setStatus('loading')
    setLoadToken((n) => n + 1)
  }, [])

  const refreshAttempt = useCallback(async () => {
    try {
      await fetchAttempt()
    } catch (err) {
      if (mountedRef.current) setActionError(describeMissionError(err))
    }
  }, [fetchAttempt])

  const validate = useCallback(async () => {
    const current = attemptRef.current
    if (!current || current.status !== 'active' || validatingRef.current) return
    validatingRef.current = true
    setValidating(true)
    setActionError(null)
    try {
      const result = await validateChallenge(current.attempt_id)
      if (!mountedRef.current) return
      commit(result.attempt)
      if (result.completed) {
        setAward(result.award)
        setCompletedNow(true)
        credentialsRef.current = null
      }
    } catch (err) {
      if (!mountedRef.current) return
      if (apiErrorCode(err) === 'attempt_not_active') void refreshAttempt()
      else setActionError(describeMissionError(err))
    } finally {
      validatingRef.current = false
      if (mountedRef.current) setValidating(false)
    }
  }, [commit, refreshAttempt])

  // Validación automática al cumplir todos los objetivos.
  const allMet =
    attempt !== null &&
    attempt.status === 'active' &&
    attempt.objectives_total > 0 &&
    attempt.objectives_completed === attempt.objectives_total
  useEffect(() => {
    if (status === 'ready' && allMet) void validate()
  }, [status, allMet, validate])

  const refreshFilesystem = useCallback(async () => {
    const credentials = credentialsRef.current
    if (!credentials) return
    try {
      const data = await getFilesystem(credentials)
      if (mountedRef.current && credentialsRef.current === credentials) setFilesystem(data)
    } catch {
      // Se conserva el último árbol conocido.
    }
  }, [])

  const execute = useCallback(
    async (command: string): Promise<LabExecuteResponse> => {
      if (runningRef.current) throw new LabExecuteError('busy', 'Ya hay un comando en ejecución.')
      const current = attemptRef.current
      if (!current || current.status !== 'active' || credentialsRef.current === null) {
        throw new LabExecuteError('failed', NOT_ACTIVE)
      }
      runningRef.current = true
      setRunning(true)
      try {
        const result = await executeChallengeCommand(current.attempt_id, command)
        if (!mountedRef.current) return result.execution
        setConnection('online')
        setConnectionError(null)
        const base = attemptRef.current
        if (base && base.attempt_id === current.attempt_id) {
          commit({
            ...base,
            objectives: result.objectives,
            objectives_completed: result.objectives_completed,
            objectives_total: result.objectives_total,
          })
        }
        setSession({ currentDirectory: result.execution.current_directory, promptPath: result.execution.prompt_path })
        if (result.execution.status !== 'empty' && command.trim() !== '') setHistory((items) => [...items, command])
        if (result.execution.filesystem_changed) await refreshFilesystem()
        return result.execution
      } catch (err) {
        if (apiErrorCode(err) === 'attempt_not_active') {
          void refreshAttempt()
          throw new LabExecuteError('failed', NOT_ACTIVE, { cause: err })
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
    [commit, refreshAttempt, refreshFilesystem],
  )

  const requestHint = useCallback(async () => {
    const current = attemptRef.current
    if (!current || current.status !== 'active' || hintPending) return
    setHintPending(true)
    setActionError(null)
    try {
      const view = await requestChallengeHint(current.attempt_id)
      if (mountedRef.current) commit({ ...view, objectives: attemptRef.current?.objectives ?? view.objectives })
    } catch (err) {
      if (mountedRef.current) setActionError(describeMissionError(err))
    } finally {
      if (mountedRef.current) setHintPending(false)
    }
  }, [commit, hintPending])

  const abandon = useCallback(async () => {
    const current = attemptRef.current
    if (!current) return false
    setActionError(null)
    try {
      const view = await abandonChallenge(current.attempt_id)
      if (mountedRef.current) commit(view)
      credentialsRef.current = null
      return true
    } catch (err) {
      if (mountedRef.current) setActionError(describeMissionError(err))
      return false
    }
  }, [commit])

  const dismissCompletion = useCallback(() => setCompletedNow(false), [])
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
    validating,
    actionError,
    award,
    completedNow,
    dismissCompletion,
    hintPending,
    reload,
    refreshAttempt,
    execute,
    requestHint,
    validate,
    abandon,
    getCredentials,
  }
}
