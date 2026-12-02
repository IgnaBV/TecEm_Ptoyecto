/** Tipos del contrato del laboratorio (docs/CONTRACT_PHASE4.md §8). */

export type LabExecutionStatus =
  | 'success'
  | 'syntax_error'
  | 'unsupported'
  | 'unknown_command'
  | 'invalid_operation'
  | 'empty'

export type LabNodeType = 'file' | 'directory'

/** Tipo de entorno (contrato Fase 6 §1): invitado, laboratorio personal o entorno de misión. */
export type LabEnvironment = 'guest' | 'personal' | 'mission'

export interface LabLimits {
  max_command_length: number
  max_nodes: number
  max_depth: number
  max_history: number
  max_file_size: number
}

/** Respuesta de POST /lab/sessions (el token solo viaja aquí). */
export interface LabSessionCreated {
  session_id: string
  token: string
  current_directory: string
  prompt_path: string
  home_directory: string
  created_at: string
  last_activity_at: string
  /** Opcional para compatibilidad con respuestas anteriores a la Fase 6. */
  environment?: LabEnvironment
}

/** Respuesta de GET /lab/sessions/{id} y de POST /lab/sessions/{id}/reset. */
export interface LabSessionState {
  session_id: string
  current_directory: string
  prompt_path: string
  home_directory: string
  created_at: string
  last_activity_at: string
  node_count: number
  history_count: number
  limits: LabLimits
  /** Opcional para compatibilidad con respuestas anteriores a la Fase 6. */
  environment?: LabEnvironment
}

export interface LabParsedCommand {
  name: string
  args: string[]
}

/** Respuesta de POST /lab/sessions/{id}/execute (200 aunque el comando falle). */
export interface LabExecuteResponse {
  execution_id: string | null
  success: boolean
  command: string
  parsed: LabParsedCommand | null
  status: LabExecutionStatus
  stdout: string
  stderr: string
  exit_code: number
  current_directory: string
  prompt_path: string
  previous_directory: string
  filesystem_changed: boolean
  clear_terminal: boolean
  duration_ms: number
  created_at: string
}

export interface LabFsNode {
  name: string
  path: string
  type: LabNodeType
  size?: number
  created_at?: string
  modified_at?: string
  /** `null` en archivos. */
  children: LabFsNode[] | null
}

/** Respuesta de GET /lab/sessions/{id}/filesystem. */
export interface LabFilesystem {
  current_directory: string
  root: LabFsNode
}

export interface LabExecutionRecord {
  execution_id: string
  seq: number
  raw_input: string
  command: string | null
  args: string[]
  cwd_before: string
  cwd_after: string
  stdout: string
  stderr: string
  exit_code: number
  status: LabExecutionStatus
  filesystem_changed: boolean
  duration_ms: number
  created_at: string
}

/** Respuesta de GET /lab/sessions/{id}/history (del más reciente al más antiguo). */
export interface LabHistoryPage {
  total: number
  limit: number
  offset: number
  items: LabExecutionRecord[]
}

export interface LabCommandInfo {
  name: string
  summary: string
  usage: string
  examples: string[]
  notes: string[]
  related_intent: string | null
}

/** Respuesta de GET /lab/commands. */
export interface LabCommandsResponse {
  commands: LabCommandInfo[]
}

/** Credenciales guardadas en localStorage (`rootquest.lab.session`). */
/**
 * Credenciales de la sesión del laboratorio. `token` es el X-Lab-Token del
 * invitado; en un laboratorio personal (cuenta) es `null` y no se envía cabecera.
 */
export interface LabCredentials {
  sessionId: string
  token: string | null
}

/** Cuerpo de error del contrato: `{"detail": {"code", "message"}}`. */
export interface LabErrorDetail {
  code: string
  message: string
}

// --- Validación en tiempo de ejecución (mínima, para no confiar a ciegas en la red) ---

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function hasStrings(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return keys.every((key) => typeof value[key] === 'string')
}

const SESSION_KEYS = ['session_id', 'current_directory', 'prompt_path', 'home_directory'] as const

export function isLabSessionCreated(value: unknown): value is LabSessionCreated {
  return isRecord(value) && hasStrings(value, [...SESSION_KEYS, 'token'])
}

export function isLabSessionState(value: unknown): value is LabSessionState {
  return isRecord(value) && hasStrings(value, SESSION_KEYS)
}

export function isLabExecuteResponse(value: unknown): value is LabExecuteResponse {
  return (
    isRecord(value) &&
    hasStrings(value, ['status', 'stdout', 'stderr', 'current_directory', 'prompt_path']) &&
    typeof value['exit_code'] === 'number' &&
    typeof value['filesystem_changed'] === 'boolean' &&
    typeof value['clear_terminal'] === 'boolean'
  )
}

export function isLabFsNode(value: unknown, depth = 0): value is LabFsNode {
  if (depth > 64 || !isRecord(value) || !hasStrings(value, ['name', 'path'])) return false
  const type = value['type']
  const children = value['children']
  if (type === 'file') return children === null || children === undefined
  if (type !== 'directory') return false
  return Array.isArray(children) && children.every((child) => isLabFsNode(child, depth + 1))
}

export function isLabFilesystem(value: unknown): value is LabFilesystem {
  return isRecord(value) && typeof value['current_directory'] === 'string' && isLabFsNode(value['root'])
}

export function isLabHistoryPage(value: unknown): value is LabHistoryPage {
  return (
    isRecord(value) &&
    Array.isArray(value['items']) &&
    value['items'].every((item) => isRecord(item) && typeof item['raw_input'] === 'string')
  )
}

export function isLabCommandsResponse(value: unknown): value is LabCommandsResponse {
  return (
    isRecord(value) &&
    Array.isArray(value['commands']) &&
    value['commands'].every((cmd) => isRecord(cmd) && hasStrings(cmd, ['name', 'summary', 'usage']))
  )
}

export function isLabErrorDetail(value: unknown): value is LabErrorDetail {
  return isRecord(value) && hasStrings(value, ['code', 'message'])
}
