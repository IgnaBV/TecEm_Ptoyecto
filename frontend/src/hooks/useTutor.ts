import { useCallback, useEffect, useRef, useState } from 'react'
import { clearLastCopied } from '../features/lab/copyBuffer.ts'
import {
  describeTutorError,
  explainTutorError,
  getTutorSuggestions,
  isExecutionNotFoundError,
  isTutorOfflineError,
  isTutorSessionError,
  sendTutorMessage,
} from '../services/tutorService.ts'
import { ATTEMPT_NOT_ACTIVE_MESSAGE, isAttemptNotActiveError } from '../services/missionsService.ts'
import type { LabCredentials } from '../types/lab.ts'
import {
  TUTOR_MAX_MESSAGE_LENGTH,
  type TutorResponse,
  type TutorSuggestion,
  type TutorSuggestionsResponse,
  type TutorTopic,
} from '../types/tutor.ts'
import type { LabConnection } from './useLabSession.ts'

/** Elección del estudiante ante una confirmación de ayuda sobre la misión. */
export type AssistanceChoice = 'accepted' | 'declined'

export type TutorEntry =
  | { id: number; role: 'user'; text: string }
  | {
      id: number
      role: 'tutor'
      response: TutorResponse
      /** Pregunta original de una confirmación de ayuda: se reenvía si el estudiante acepta. */
      question?: string
      /** Solo en confirmaciones: qué eligió el estudiante. */
      assistance?: AssistanceChoice
      /** En una explicación de error: la ejecución explicada ("Ver cómo avanzar" la reutiliza). */
      explainExecutionId?: string | null
      /** En una explicación con oferta: el estudiante ya pidió la orientación. */
      guidanceRequested?: boolean
    }

type TutorAnswerEntry = Extract<TutorEntry, { role: 'tutor' }>

/** Lo que se pidió al tutor (se conserva para poder reintentarlo). */
export type TutorRequest =
  | { kind: 'message'; message: string; acceptAssistance?: boolean }
  | { kind: 'topic'; topic: TutorTopic }
  | { kind: 'explain'; executionId: string | null; acceptAssistance?: boolean }

export interface TutorError {
  message: string
  request: TutorRequest
  /** `false` si reintentar no tiene sentido (p. ej. el intento ya no está activo). Por defecto, `true`. */
  retryable?: boolean
}

export type TutorAvailability = 'checking' | 'available' | 'no_model' | 'offline'
export type TutorSuggestionsStatus = 'idle' | 'loading' | 'ready' | 'error'

export const EXPLAIN_LAST_ERROR_LABEL = 'Explicar el último error'
/** Texto de la petición de orientación tras un diagnóstico (contrato Fase 6.1 §4). */
export const GUIDANCE_LABEL = 'Ver cómo avanzar'
/** Entradas que se conservan en memoria por conversación. */
export const MAX_TUTOR_ENTRIES = 100

export interface UseTutorOptions {
  sessionId: string | null
  /** Época del laboratorio: cambia al reiniciar o al renovar la sesión. */
  epoch: number
  connection: LabConnection
  /** El panel está abierto (solo entonces se piden sugerencias). */
  open: boolean
  /** Número de ejecuciones del laboratorio: al cambiar se refrescan las sugerencias. */
  historyLength: number
  getCredentials: () => LabCredentials | null
  /** La sesión ya no es válida (401/403/404): el laboratorio debe reconectar. */
  onSessionInvalid?: () => void
  /** Una respuesta ha hecho perder la bonificación por autonomía: conviene refrescar el intento. */
  onAutonomyAffected?: () => void
  /** El intento ya no está activo (409 `attempt_not_active`): conviene refrescarlo. */
  onAttemptNotActive?: () => void
}

export interface TutorApi {
  entries: readonly TutorEntry[]
  status: 'idle' | 'sending'
  error: TutorError | null
  availability: TutorAvailability
  suggestions: readonly TutorSuggestion[]
  suggestionsStatus: TutorSuggestionsStatus
  lastError: TutorSuggestionsResponse['last_error']
  /** Envía una pregunta. Devuelve `false` si no se envió (vacía, demasiado larga u ocupado). */
  send: (message: string) => boolean
  askTopic: (topic: TutorTopic, label: string) => boolean
  /** Acepta la ayuda sobre la misión: reenvía la pregunta original con `accept_assistance`. */
  acceptAssistance: (entryId: number) => boolean
  /** Rechaza la ayuda sobre la misión: no se envía nada al tutor. */
  declineAssistance: (entryId: number) => void
  /** "Ver cómo avanzar": repite la explicación del error con `accept_assistance: true`. */
  requestGuidance: (entryId: number) => boolean
  explainError: (executionId: string | null, label?: string) => boolean
  pickSuggestion: (suggestion: TutorSuggestion) => boolean
  retry: () => void
  dismissError: () => void
  clear: () => void
}

interface ConversationState {
  key: string | null
  entries: TutorEntry[]
  sending: boolean
  error: TutorError | null
  offline: boolean
  modelUnavailable: boolean | null
}

interface SuggestionsState {
  key: string | null
  /** Petición a la que corresponde el último resultado. */
  signature: string | null
  data: TutorSuggestionsResponse | null
  failed: boolean
  offline: boolean
}

const emptyConversation = (key: string | null): ConversationState => ({
  key,
  entries: [],
  sending: false,
  error: null,
  offline: false,
  modelUnavailable: null,
})

const emptySuggestions = (key: string | null): SuggestionsState => ({
  key,
  signature: null,
  data: null,
  failed: false,
  offline: false,
})

function call(credentials: LabCredentials, request: TutorRequest, signal: AbortSignal): Promise<TutorResponse> {
  switch (request.kind) {
    case 'message':
      return sendTutorMessage(
        credentials,
        request.acceptAssistance === true
          ? { message: request.message, accept_assistance: true }
          : { message: request.message },
        signal,
      )
    case 'topic':
      return sendTutorMessage(credentials, { topic: request.topic }, signal)
    case 'explain':
      return explainTutorError(credentials, request.executionId, signal, {
        acceptAssistance: request.acceptAssistance === true,
      })
  }
}

/**
 * Conversación con el tutor. Vive solo en memoria, separada por sesión y
 * época: al reiniciar el entorno o renovarse la sesión empieza vacía.
 * El tutor nunca ejecuta nada; este hook solo envía preguntas.
 */
export function useTutor({
  sessionId,
  epoch,
  connection,
  open,
  historyLength,
  getCredentials,
  onSessionInvalid,
  onAutonomyAffected,
  onAttemptNotActive,
}: UseTutorOptions): TutorApi {
  const key = sessionId === null ? null : `${sessionId}#${epoch}`
  const [conversation, setConversation] = useState<ConversationState>(() => emptyConversation(key))
  const [suggestionsState, setSuggestionsState] = useState<SuggestionsState>(() => emptySuggestions(key))
  const [refreshToken, setRefreshToken] = useState(0)

  const keyRef = useRef(key)
  const sendingRef = useRef(false)
  const controllerRef = useRef<AbortController | null>(null)
  const nextIdRef = useRef(1)
  const onSessionInvalidRef = useRef(onSessionInvalid)
  const onAutonomyAffectedRef = useRef(onAutonomyAffected)
  const onAttemptNotActiveRef = useRef(onAttemptNotActive)

  useEffect(() => {
    onSessionInvalidRef.current = onSessionInvalid
    onAutonomyAffectedRef.current = onAutonomyAffected
    onAttemptNotActiveRef.current = onAttemptNotActive
  }, [onSessionInvalid, onAutonomyAffected, onAttemptNotActive])

  // Cambio de sesión o de época: se olvida la petición en curso.
  useEffect(() => {
    keyRef.current = key
    return () => {
      controllerRef.current?.abort()
      controllerRef.current = null
      sendingRef.current = false
      // Reinicio o sesión nueva: el último comando copiado ya no debe pegarse.
      clearLastCopied()
    }
  }, [key])

  // La conversación de otra sesión/época nunca se muestra.
  const current = conversation.key === key ? conversation : emptyConversation(key)
  const currentSuggestions = suggestionsState.key === key ? suggestionsState : emptySuggestions(key)

  const update = useCallback((requestKey: string | null, patch: (state: ConversationState) => ConversationState) => {
    setConversation((prev) => {
      if (keyRef.current !== requestKey) return prev
      return patch(prev.key === requestKey ? prev : emptyConversation(requestKey))
    })
  }, [])

  const refreshSuggestions = useCallback(() => setRefreshToken((n) => n + 1), [])

  const run = useCallback(
    (request: TutorRequest, userText: string | null): boolean => {
      const requestKey = keyRef.current
      const credentials = getCredentials()
      if (sendingRef.current || requestKey === null || credentials === null) return false

      sendingRef.current = true
      const controller = new AbortController()
      controllerRef.current = controller
      update(requestKey, (state) => ({
        ...state,
        sending: true,
        error: null,
        entries:
          userText === null
            ? state.entries
            : [...state.entries, { id: nextIdRef.current++, role: 'user' as const, text: userText }].slice(
                -MAX_TUTOR_ENTRIES,
              ),
      }))

      call(credentials, request, controller.signal)
        .then(
          (response) => {
            if (controller.signal.aborted) return
            const question =
              request.kind === 'message' && response.response_type === 'assistance_confirmation'
                ? request.message
                : undefined
            const explainExecutionId =
              request.kind === 'explain' ? (request.executionId ?? response.diagnosis?.execution_id ?? null) : undefined
            update(requestKey, (state) => ({
              ...state,
              sending: false,
              offline: false,
              modelUnavailable:
                response.status === 'model_unavailable' ? true : response.source === 'model' ? false : state.modelUnavailable,
              entries: [
                ...state.entries,
                {
                  id: nextIdRef.current++,
                  role: 'tutor' as const,
                  response,
                  ...(question === undefined ? {} : { question }),
                  ...(explainExecutionId === undefined ? {} : { explainExecutionId }),
                },
              ].slice(-MAX_TUTOR_ENTRIES),
            }))
            if (response.autonomy_affected) onAutonomyAffectedRef.current?.()
          },
          (err: unknown) => {
            if (controller.signal.aborted) return
            const notActive = isAttemptNotActiveError(err)
            update(requestKey, (state) => ({
              ...state,
              sending: false,
              offline: isTutorOfflineError(err),
              error: notActive
                ? { message: ATTEMPT_NOT_ACTIVE_MESSAGE, request, retryable: false }
                : { message: describeTutorError(err), request },
            }))
            if (isExecutionNotFoundError(err)) refreshSuggestions()
            if (isTutorSessionError(err)) onSessionInvalidRef.current?.()
            if (notActive) onAttemptNotActiveRef.current?.()
          },
        )
        .finally(() => {
          if (controllerRef.current === controller) {
            controllerRef.current = null
            sendingRef.current = false
          }
        })
      return true
    },
    [getCredentials, update, refreshSuggestions],
  )

  const send = useCallback(
    (message: string) => {
      const text = message.trim()
      if (text === '' || text.length > TUTOR_MAX_MESSAGE_LENGTH) return false
      return run({ kind: 'message', message: text }, text)
    },
    [run],
  )

  const askTopic = useCallback((topic: TutorTopic, label: string) => run({ kind: 'topic', topic }, label), [run])

  const entries = current.entries
  const patchTutorEntry = useCallback(
    (entryId: number, patch: Partial<TutorAnswerEntry>) => {
      update(keyRef.current, (state) => ({
        ...state,
        entries: state.entries.map((item) =>
          item.role === 'tutor' && item.id === entryId ? { ...item, ...patch } : item,
        ),
      }))
    },
    [update],
  )

  const acceptAssistance = useCallback(
    (entryId: number): boolean => {
      const entry = entries.find(
        (item): item is TutorAnswerEntry => item.role === 'tutor' && item.id === entryId,
      )
      if (!entry || entry.question === undefined || entry.assistance !== undefined) return false
      const started = run({ kind: 'message', message: entry.question, acceptAssistance: true }, null)
      if (started) patchTutorEntry(entryId, { assistance: 'accepted' })
      return started
    },
    [entries, run, patchTutorEntry],
  )

  const declineAssistance = useCallback(
    (entryId: number) => {
      const entry = entries.find((item): item is TutorAnswerEntry => item.role === 'tutor' && item.id === entryId)
      if (entry && entry.assistance === undefined) patchTutorEntry(entryId, { assistance: 'declined' })
    },
    [entries, patchTutorEntry],
  )

  const requestGuidance = useCallback(
    (entryId: number): boolean => {
      const entry = entries.find((item): item is TutorAnswerEntry => item.role === 'tutor' && item.id === entryId)
      if (!entry || !entry.response.assistance_offer || entry.guidanceRequested === true) return false
      const started = run(
        { kind: 'explain', executionId: entry.explainExecutionId ?? null, acceptAssistance: true },
        GUIDANCE_LABEL,
      )
      if (started) patchTutorEntry(entryId, { guidanceRequested: true })
      return started
    },
    [entries, run, patchTutorEntry],
  )

  const explainError = useCallback(
    (executionId: string | null, label: string = EXPLAIN_LAST_ERROR_LABEL) =>
      run({ kind: 'explain', executionId }, label),
    [run],
  )

  const pickSuggestion = useCallback(
    (suggestion: TutorSuggestion) =>
      suggestion.action === 'topic'
        ? askTopic(suggestion.topic, suggestion.label)
        : explainError(suggestion.execution_id, suggestion.label),
    [askTopic, explainError],
  )

  const retryRequest = current.error?.request ?? null
  const retry = useCallback(() => {
    if (retryRequest) run(retryRequest, null)
  }, [retryRequest, run])

  const dismissError = useCallback(() => {
    update(keyRef.current, (state) => ({ ...state, error: null }))
  }, [update])

  const clear = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
    sendingRef.current = false
    clearLastCopied()
    update(keyRef.current, (state) => ({ ...emptyConversation(state.key), modelUnavailable: state.modelUnavailable }))
  }, [update])

  // Sugerencias: al abrir el panel y tras cada ejecución del laboratorio.
  const shouldFetch = open && key !== null && connection === 'online'
  const signature = shouldFetch ? `${key}|${historyLength}|${refreshToken}` : null
  useEffect(() => {
    if (signature === null) return undefined
    const credentials = getCredentials()
    if (!credentials) return undefined
    const controller = new AbortController()
    getTutorSuggestions(credentials, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) {
          setSuggestionsState({ key, signature, data, failed: false, offline: false })
        }
      },
      (err: unknown) => {
        if (controller.signal.aborted) return
        setSuggestionsState((prev) => ({
          ...(prev.key === key ? prev : emptySuggestions(key)),
          signature,
          failed: true,
          offline: isTutorOfflineError(err),
        }))
      },
    )
    return () => controller.abort()
  }, [signature, key, getCredentials])

  let suggestionsStatus: TutorSuggestionsStatus = 'idle'
  if (signature !== null && currentSuggestions.signature !== signature) suggestionsStatus = 'loading'
  else if (currentSuggestions.failed) suggestionsStatus = 'error'
  else if (currentSuggestions.data) suggestionsStatus = 'ready'

  let availability: TutorAvailability = 'checking'
  if (connection === 'offline' || current.offline || currentSuggestions.offline) availability = 'offline'
  else if (current.modelUnavailable === true) availability = 'no_model'
  else if (currentSuggestions.data) availability = currentSuggestions.data.model_available ? 'available' : 'no_model'
  else if (current.modelUnavailable === false) availability = 'available'

  return {
    entries: current.entries,
    status: current.sending ? 'sending' : 'idle',
    error: current.error,
    availability,
    suggestions: currentSuggestions.data?.suggestions ?? [],
    suggestionsStatus,
    lastError: currentSuggestions.data?.last_error ?? null,
    send,
    askTopic,
    acceptAssistance,
    declineAssistance,
    requestGuidance,
    explainError,
    pickSuggestion,
    retry,
    dismissError,
    clear,
  }
}
