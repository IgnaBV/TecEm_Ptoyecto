import { useCallback, useEffect, useRef, useState } from 'react'
import { clearLastCopied } from '../features/lab/copyBuffer.ts'
import { isUnauthorizedError } from '../services/authService.ts'
import {
  claimGuestLab,
  createPersonalLab,
  createSession,
  describeLabError,
  executeCommand,
  getCommands,
  getFilesystem,
  getHistory,
  getPersonalLab,
  getSession,
  isInvalidSessionError,
  isMissingPersonalLabError,
  labErrorCode,
  resetSession,
} from '../services/labService.ts'
import type {
  LabCommandInfo,
  LabCredentials,
  LabExecuteResponse,
  LabFilesystem,
  LabSessionState,
} from '../types/lab.ts'
import { useOptionalAuth } from './useAuth.ts'

export const LAB_STORAGE_KEY = 'rootquest.lab.session'

export const NEW_SESSION_NOTICE = 'Tu entorno anterior ya no estaba disponible. Se creó un entorno nuevo.'

export type LabConnection = 'connecting' | 'online' | 'offline'
export type LabCommandsStatus = 'idle' | 'loading' | 'ready' | 'error'
/**
 * Aviso para vincular el laboratorio de invitado a la cuenta:
 * - `choose`: no hay laboratorio personal; el de invitado sigue activo mientras se elige.
 * - `offer`: ya hay laboratorio personal y queda un laboratorio de invitado guardado.
 */
export type LabLinkPrompt = 'choose' | 'offer' | null

export interface LabSessionInfo {
  sessionId: string
  currentDirectory: string
  promptPath: string
  homeDirectory: string
}

export type LabExecuteErrorKind = 'busy' | 'no_session' | 'session_renewed' | 'failed'

/** Error de `execute`: el componente decide cómo mostrarlo. */
export class LabExecuteError extends Error {
  readonly kind: LabExecuteErrorKind
  constructor(kind: LabExecuteErrorKind, message: string, options?: { cause?: unknown }) {
    super(message, options)
    this.name = 'LabExecuteError'
    this.kind = kind
  }
}

export interface LabSessionApi {
  session: LabSessionInfo | null
  connection: LabConnection
  /** Último error de conexión (texto en español) o `null`. */
  error: string | null
  /** Aviso para el usuario (p. ej. "Se creó un entorno nuevo"). */
  notice: string | null
  dismissNotice: () => void
  /** El laboratorio activo es el personal de la cuenta. */
  personal: boolean
  linkPrompt: LabLinkPrompt
  /** Error de la última vinculación (texto en español) o `null`. */
  linkError: string | null
  linking: boolean
  /** 409 `personal_lab_exists`: hay que elegir qué laboratorio conservar. */
  conflictOpen: boolean
  /** Vincula el laboratorio de invitado a la cuenta (sin archivar el personal). */
  linkGuestLab: () => Promise<void>
  /** Vincula y archiva el laboratorio personal anterior. */
  replaceAndLinkGuestLab: () => Promise<void>
  /** Sin laboratorio personal: crea uno nuevo y deja el de invitado intacto. */
  startPersonalLab: () => Promise<void>
  /** Cierra el diálogo de conflicto sin tocar nada. */
  keepPersonalLab: () => void
  dismissLinkPrompt: () => void
  /** Hay un comando en curso. */
  running: boolean
  filesystem: LabFilesystem | null
  /** Historial del backend (del más antiguo al más reciente) para ↑/↓. */
  history: readonly string[]
  commands: readonly LabCommandInfo[] | null
  commandsStatus: LabCommandsStatus
  /**
   * Cambia cada vez que la terminal debe empezar de cero (sesión nueva o
   * reinicio). 0 mientras no hay sesión.
   */
  epoch: number
  /** Ejecuta un comando. Serializado: rechaza con `busy` si ya hay uno en curso. */
  execute: (command: string) => Promise<LabExecuteResponse>
  /** Reinicia el entorno (la confirmación la pide la interfaz antes). */
  reset: () => Promise<void>
  /** Reintenta la conexión. */
  retry: () => void
  refreshFilesystem: () => Promise<void>
  loadCommands: () => void
  /** Credenciales actuales (para otros servicios de la sesión, p. ej. el tutor). */
  getCredentials: () => LabCredentials | null
}

/** Credenciales anónimas guardadas: el único dato del laboratorio que va a localStorage. */
interface GuestCredentials {
  sessionId: string
  token: string
}

function readStoredCredentials(): GuestCredentials | null {
  try {
    const raw = window.localStorage.getItem(LAB_STORAGE_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null) return null
    const { sessionId, token } = parsed as Record<string, unknown>
    if (typeof sessionId !== 'string' || typeof token !== 'string' || !sessionId || !token) return null
    return { sessionId, token }
  } catch {
    return null
  }
}

function storeCredentials(credentials: GuestCredentials): void {
  try {
    window.localStorage.setItem(LAB_STORAGE_KEY, JSON.stringify(credentials))
  } catch {
    // Sin almacenamiento (modo privado, cuota…): la sesión dura lo que la pestaña.
  }
}

function clearStoredCredentials(): void {
  try {
    window.localStorage.removeItem(LAB_STORAGE_KEY)
  } catch {
    // Nada que borrar si el almacenamiento no está disponible.
  }
}

function toInfo(data: {
  session_id: string
  current_directory: string
  prompt_path: string
  home_directory: string
}): LabSessionInfo {
  return {
    sessionId: data.session_id,
    currentDirectory: data.current_directory,
    promptPath: data.prompt_path,
    homeDirectory: data.home_directory,
  }
}

function personalCredentials(state: LabSessionState): LabCredentials {
  return { sessionId: state.session_id, token: null }
}

/**
 * Laboratorio del laboratorio (invitado o personal de la cuenta).
 * - Sin cuenta (o cuenta todavía sin comprobar): invitado con X-Lab-Token, como siempre.
 * - Con sesión: laboratorio personal con cookie y CSRF, sin X-Lab-Token.
 * Al cambiar de identidad (entrar, salir o caducar) se olvida el estado en memoria,
 * pero nunca se borra el laboratorio personal.
 */
export function useLabSession(): LabSessionApi {
  const auth = useOptionalAuth()
  const labMode: 'pending' | 'personal' | 'guest' =
    auth === null || auth.status === 'error' || auth.status === 'guest'
      ? 'guest'
      : auth.status === 'loading'
        ? 'pending'
        : 'personal'
  const userId = auth?.user?.id ?? null
  const expireSession = auth?.expireSession ?? null

  const [session, setSession] = useState<LabSessionInfo | null>(null)
  const [connection, setConnection] = useState<LabConnection>('connecting')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [personal, setPersonal] = useState(false)
  const [linkPrompt, setLinkPrompt] = useState<LabLinkPrompt>(null)
  const [linkError, setLinkError] = useState<string | null>(null)
  const [linking, setLinking] = useState(false)
  const [conflictOpen, setConflictOpen] = useState(false)
  const [running, setRunning] = useState(false)
  const [filesystem, setFilesystem] = useState<LabFilesystem | null>(null)
  const [history, setHistory] = useState<readonly string[]>([])
  const [commands, setCommands] = useState<readonly LabCommandInfo[] | null>(null)
  const [commandsStatus, setCommandsStatus] = useState<LabCommandsStatus>('idle')
  const [epoch, setEpoch] = useState(0)
  const [attempt, setAttempt] = useState(0)

  const credentialsRef = useRef<LabCredentials | null>(null)
  const sessionRef = useRef<LabSessionInfo | null>(null)
  const identityRef = useRef<string | null>(null)
  const runningRef = useRef(false)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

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

  /** Carga explorador e historial de un laboratorio recién conectado. */
  const loadPanels = useCallback(async (credentials: LabCredentials, signal?: AbortSignal) => {
    const [fs, past] = await Promise.allSettled([
      getFilesystem(credentials, signal),
      getHistory(credentials, { limit: 50 }, signal),
    ])
    if (signal?.aborted || !mountedRef.current || credentialsRef.current !== credentials) return
    if (fs.status === 'fulfilled') setFilesystem(fs.value)
    if (past.status === 'fulfilled') {
      setHistory(past.value.items.map((item) => item.raw_input).reverse())
    }
  }, [])

  /** Aplica una sesión (nueva o recuperada) al estado. */
  const adopt = useCallback((credentials: LabCredentials, info: LabSessionInfo) => {
    const changed = sessionRef.current?.sessionId !== info.sessionId
    credentialsRef.current = credentials
    sessionRef.current = info
    // Solo el invitado se guarda; el laboratorio personal no tiene token que guardar.
    if (credentials.token !== null) storeCredentials({ sessionId: credentials.sessionId, token: credentials.token })
    setPersonal(credentials.token === null)
    setSession(info)
    setConnection('online')
    setError(null)
    if (changed) {
      setEpoch((n) => n + 1)
      setFilesystem(null)
      setHistory([])
    }
  }, [])

  const createAndAdopt = useCallback(
    async (signal?: AbortSignal) => {
      const created = await createSession(signal)
      if (signal?.aborted) return
      adopt({ sessionId: created.session_id, token: created.token }, toInfo(created))
    },
    [adopt],
  )

  /** Laboratorio personal: GET /lab/me y, si no existe, POST /lab/me. */
  const renewPersonal = useCallback(async () => {
    let state: LabSessionState
    try {
      state = await getPersonalLab()
    } catch (err) {
      if (!isMissingPersonalLabError(err)) throw err
      state = await createPersonalLab()
    }
    adopt(personalCredentials(state), toInfo(state))
    if (credentialsRef.current) await loadPanels(credentialsRef.current)
  }, [adopt, loadPanels])

  /** Recupera la sesión activa tras un 404/403: personal si lo es, anónima si no. */
  const renewSession = useCallback(async () => {
    const current = credentialsRef.current
    if (current !== null && current.token === null) await renewPersonal()
    else await createAndAdopt()
  }, [createAndAdopt, renewPersonal])

  /** Olvida el estado en memoria al cambiar de identidad (la cuenta no se borra). */
  const resetLocal = useCallback(() => {
    credentialsRef.current = null
    sessionRef.current = null
    setSession(null)
    setConnection('connecting')
    setError(null)
    setNotice(null)
    setPersonal(false)
    setLinkPrompt(null)
    setLinkError(null)
    setConflictOpen(false)
    setFilesystem(null)
    setHistory([])
    clearLastCopied()
  }, [])

  // Conexión inicial, cambios de identidad y reintentos.
  useEffect(() => {
    if (labMode === 'pending') return undefined

    const identity = `${labMode}:${userId ?? ''}`
    if (identityRef.current !== null && identityRef.current !== identity) resetLocal()
    identityRef.current = identity

    const controller = new AbortController()
    const { signal } = controller

    const connectGuest = async () => {
      const current = credentialsRef.current
      const stored =
        current !== null && current.token !== null
          ? { sessionId: current.sessionId, token: current.token }
          : readStoredCredentials()
      if (stored) {
        try {
          const state = await getSession(stored, signal)
          if (signal.aborted) return
          adopt(stored, toInfo(state))
        } catch (err) {
          if (!isInvalidSessionError(err)) throw err
          await createAndAdopt(signal)
          if (!signal.aborted) setNotice(NEW_SESSION_NOTICE)
        }
      } else {
        await createAndAdopt(signal)
      }
      if (signal.aborted) return
      if (credentialsRef.current) await loadPanels(credentialsRef.current, signal)
    }

    const connectPersonal = async () => {
      let state: LabSessionState
      try {
        state = await getPersonalLab(signal)
      } catch (err) {
        if (signal.aborted) return
        if (!isMissingPersonalLabError(err)) throw err
        if (readStoredCredentials()) {
          // Hay un laboratorio de invitado: se usa mientras el usuario elige cómo vincularlo.
          setLinkPrompt('choose')
          await connectGuest()
          return
        }
        state = await createPersonalLab(signal)
      }
      if (signal.aborted) return
      adopt(personalCredentials(state), toInfo(state))
      setLinkPrompt(readStoredCredentials() ? 'offer' : null)
      if (credentialsRef.current) await loadPanels(credentialsRef.current, signal)
    }

    const connect = labMode === 'personal' ? connectPersonal : connectGuest

    connect().catch((err: unknown) => {
      if (signal.aborted) return
      if (labMode === 'personal' && isUnauthorizedError(err)) {
        expireSession?.()
        return
      }
      setConnection('offline')
      setError(describeLabError(err))
    })

    return () => controller.abort()
  }, [attempt, labMode, userId, adopt, createAndAdopt, loadPanels, resetLocal, expireSession])

  const retry = useCallback(() => {
    setConnection('connecting')
    setError(null)
    setAttempt((n) => n + 1)
  }, [])

  /** Vincula el invitado guardado a la cuenta (POST …/claim). */
  const claimGuest = useCallback(
    async (replaceActive: boolean) => {
      const guest = readStoredCredentials()
      if (!guest) {
        setLinkPrompt(null)
        return
      }
      setLinking(true)
      setLinkError(null)
      try {
        const state = await claimGuestLab(guest, replaceActive)
        if (!mountedRef.current) return
        clearStoredCredentials()
        setConflictOpen(false)
        setLinkPrompt(null)
        adopt(personalCredentials(state), toInfo(state))
        if (credentialsRef.current) void loadPanels(credentialsRef.current)
      } catch (err) {
        if (!mountedRef.current) return
        const code = labErrorCode(err)
        if (code === 'personal_lab_exists') {
          setConflictOpen(true)
        } else if (code === 'already_claimed') {
          // Ya era de esta cuenta: basta con cargar el laboratorio personal.
          clearStoredCredentials()
          setLinkPrompt(null)
          setAttempt((n) => n + 1)
        } else if (isUnauthorizedError(err)) {
          expireSession?.()
        } else {
          if (isInvalidSessionError(err) || code === 'lab_token_invalid') {
            // El invitado guardado ya no sirve: no se puede vincular nunca.
            clearStoredCredentials()
            setLinkPrompt(null)
          }
          setLinkError(describeLabError(err))
        }
      } finally {
        if (mountedRef.current) setLinking(false)
      }
    },
    [adopt, expireSession, loadPanels],
  )

  const linkGuestLab = useCallback(() => claimGuest(false), [claimGuest])
  const replaceAndLinkGuestLab = useCallback(() => claimGuest(true), [claimGuest])

  const startPersonalLab = useCallback(async () => {
    setLinking(true)
    setLinkError(null)
    try {
      const state = await createPersonalLab()
      if (!mountedRef.current) return
      setLinkPrompt(null)
      adopt(personalCredentials(state), toInfo(state))
      if (credentialsRef.current) void loadPanels(credentialsRef.current)
    } catch (err) {
      if (!mountedRef.current) return
      if (isUnauthorizedError(err)) expireSession?.()
      else setLinkError(describeLabError(err))
    } finally {
      if (mountedRef.current) setLinking(false)
    }
  }, [adopt, expireSession, loadPanels])

  const keepPersonalLab = useCallback(() => setConflictOpen(false), [])
  const dismissLinkPrompt = useCallback(() => {
    setLinkPrompt(null)
    setLinkError(null)
  }, [])

  const execute = useCallback(
    async (command: string): Promise<LabExecuteResponse> => {
      if (runningRef.current) {
        throw new LabExecuteError('busy', 'Ya hay un comando en ejecución.')
      }
      const credentials = credentialsRef.current
      if (!credentials) {
        throw new LabExecuteError('no_session', 'El laboratorio todavía no está conectado.')
      }

      runningRef.current = true
      setRunning(true)
      try {
        const result = await executeCommand(credentials, command)
        if (!mountedRef.current) return result
        const previous = sessionRef.current
        const info: LabSessionInfo = {
          sessionId: credentials.sessionId,
          currentDirectory: result.current_directory,
          promptPath: result.prompt_path,
          homeDirectory: previous?.homeDirectory ?? '',
        }
        sessionRef.current = info
        setSession(info)
        setConnection('online')
        setError(null)
        if (result.status !== 'empty' && command.trim() !== '') {
          setHistory((items) => [...items, command])
        }
        if (result.filesystem_changed || result.current_directory !== previous?.currentDirectory) {
          await refreshFilesystem()
        }
        return result
      } catch (err) {
        if (credentials.token === null && isUnauthorizedError(err)) {
          expireSession?.()
          throw new LabExecuteError('failed', describeLabError(err), { cause: err })
        }
        if (isInvalidSessionError(err)) {
          try {
            await renewSession()
            setNotice(NEW_SESSION_NOTICE)
            void refreshFilesystem()
          } catch (createError) {
            setConnection('offline')
            setError(describeLabError(createError))
            throw new LabExecuteError('failed', describeLabError(createError), { cause: createError })
          }
          throw new LabExecuteError('session_renewed', NEW_SESSION_NOTICE, { cause: err })
        }
        const message = describeLabError(err)
        setConnection('offline')
        setError(message)
        throw new LabExecuteError('failed', message, { cause: err })
      } finally {
        runningRef.current = false
        if (mountedRef.current) setRunning(false)
      }
    },
    [expireSession, refreshFilesystem, renewSession],
  )

  const reset = useCallback(async () => {
    const credentials = credentialsRef.current
    if (!credentials) throw new LabExecuteError('no_session', 'El laboratorio todavía no está conectado.')
    if (runningRef.current) throw new LabExecuteError('busy', 'Espera a que termine el comando en curso.')
    runningRef.current = true
    setRunning(true)
    try {
      const state = await resetSession(credentials)
      const info = toInfo(state)
      sessionRef.current = info
      setSession(info)
      setConnection('online')
      setError(null)
      setHistory([])
      setEpoch((n) => n + 1)
      await refreshFilesystem()
    } catch (err) {
      if (credentials.token === null && isUnauthorizedError(err)) {
        expireSession?.()
        return
      }
      if (isInvalidSessionError(err)) {
        // Si la sesión ya no existía, el resultado es el mismo: un entorno nuevo.
        await renewSession()
        await refreshFilesystem()
        return
      }
      throw err
    } finally {
      runningRef.current = false
      if (mountedRef.current) setRunning(false)
    }
  }, [expireSession, refreshFilesystem, renewSession])

  const loadCommands = useCallback(() => {
    if (commandsStatus === 'loading' || commandsStatus === 'ready') return
    setCommandsStatus('loading')
    getCommands().then(
      (data) => {
        if (!mountedRef.current) return
        setCommands(data.commands)
        setCommandsStatus('ready')
      },
      () => {
        if (mountedRef.current) setCommandsStatus('error')
      },
    )
  }, [commandsStatus])

  const dismissNotice = useCallback(() => setNotice(null), [])
  const getCredentials = useCallback(() => credentialsRef.current, [])

  return {
    session,
    connection,
    error,
    notice,
    dismissNotice,
    personal,
    linkPrompt,
    linkError,
    linking,
    conflictOpen,
    linkGuestLab,
    replaceAndLinkGuestLab,
    startPersonalLab,
    keepPersonalLab,
    dismissLinkPrompt,
    running,
    filesystem,
    history,
    commands,
    commandsStatus,
    epoch,
    execute,
    reset,
    retry,
    refreshFilesystem,
    loadCommands,
    getCredentials,
  }
}
