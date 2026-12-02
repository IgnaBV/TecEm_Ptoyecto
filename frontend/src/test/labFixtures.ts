import { vi } from 'vitest'
import type {
  LabCommandInfo,
  LabExecuteResponse,
  LabFilesystem,
  LabFsNode,
  LabSessionCreated,
  LabSessionState,
} from '../types/lab.ts'
import { healthyResponse, jsonResponse } from './fixtures.ts'
import { authResponse, NOT_AUTHENTICATED } from './authFixtures.ts'
import { tutorResponse, tutorSuggestions } from './tutorFixtures.ts'

export const API = 'http://localhost:8000/api/v1'
const HOME = '/home/estudiante'
const NOW = '2026-12-01T12:00:00Z'

export const LIMITS = { max_command_length: 500, max_nodes: 500, max_depth: 16, max_history: 1000, max_file_size: 65536 }

export function sessionCreated(id = 'sess-1', token = 'tok-1'): LabSessionCreated {
  return {
    session_id: id,
    token,
    current_directory: HOME,
    prompt_path: '~',
    home_directory: HOME,
    created_at: NOW,
    last_activity_at: NOW,
  }
}

export function sessionState(id = 'sess-1', cwd = HOME): LabSessionState {
  return {
    session_id: id,
    current_directory: cwd,
    prompt_path: promptFor(cwd),
    home_directory: HOME,
    created_at: NOW,
    last_activity_at: NOW,
    node_count: 6,
    history_count: 0,
    limits: LIMITS,
  }
}

export function promptFor(cwd: string): string {
  if (cwd === HOME) return '~'
  if (cwd.startsWith(`${HOME}/`)) return `~${cwd.slice(HOME.length)}`
  return cwd
}

export function executeResponse(overrides: Partial<LabExecuteResponse> = {}): LabExecuteResponse {
  return {
    execution_id: 'exec-1',
    success: true,
    command: 'pwd',
    parsed: { name: 'pwd', args: [] },
    status: 'success',
    stdout: '',
    stderr: '',
    exit_code: 0,
    current_directory: HOME,
    prompt_path: '~',
    previous_directory: HOME,
    filesystem_changed: false,
    clear_terminal: false,
    duration_ms: 1,
    created_at: NOW,
    ...overrides,
  }
}

export const COMMANDS: LabCommandInfo[] = [
  {
    name: 'mkdir',
    summary: 'Crea directorios',
    usage: 'mkdir DIRECTORIO...',
    examples: ['mkdir proyectos'],
    notes: ['El directorio padre debe existir.'],
    related_intent: 'crear_directorio',
  },
  { name: 'help', summary: 'Muestra la ayuda', usage: 'help [COMANDO]', examples: ['help ls'], notes: [], related_intent: null },
]

function dir(path: string, children: LabFsNode[]): LabFsNode {
  const name = path === '/' ? '/' : (path.split('/').at(-1) ?? path)
  return { name, path, type: 'directory', size: 0, created_at: NOW, modified_at: NOW, children }
}

function file(path: string): LabFsNode {
  return { name: path.split('/').at(-1) ?? path, path, type: 'file', size: 10, created_at: NOW, modified_at: NOW, children: null }
}

/** Árbol inicial del contrato (§3) con entradas extra en el home. */
export function filesystem(
  cwd = HOME,
  homeEntries: { name: string; type: 'file' | 'directory' }[] = [
    { name: 'descargas', type: 'directory' },
    { name: 'documentos', type: 'directory' },
    { name: 'notas.txt', type: 'file' },
    { name: 'readme.txt', type: 'file' },
  ],
): LabFilesystem {
  const entries = [...homeEntries].sort((a, b) =>
    a.type === b.type ? a.name.localeCompare(b.name) : a.type === 'directory' ? -1 : 1,
  )
  const homeChildren = entries.map((entry) => {
    const path = `${HOME}/${entry.name}`
    if (entry.type === 'file') return file(path)
    return entry.name === 'documentos' ? dir(path, [file(`${path}/bienvenida.txt`)]) : dir(path, [])
  })
  return {
    current_directory: cwd,
    root: dir('/', [dir('/home', [dir(HOME, homeChildren)])]),
  }
}

interface FakeEntry {
  name: string
  type: 'file' | 'directory'
}

export interface FakeLabBackend {
  fetch: ReturnType<typeof vi.fn>
  /** Sesiones conocidas por el backend (id → token). */
  sessions: Map<string, string>
  entries: FakeEntry[]
  cwd: string
  calls: { method: string; path: string; headers: Record<string, string>; body: unknown }[]
  /** Si se define, sustituye la respuesta de execute. */
  onExecute: ((command: string) => Response | Promise<Response>) | null
  /** Si se define, sustituye las respuestas de …/tutor/* (suffix = "/tutor/message", etc.). */
  onTutor: ((suffix: string, body: unknown) => Response | Promise<Response>) | null
  offline: boolean
  /** Cuenta iniciada: /auth/me responde 200 y los laboratorios personales están disponibles. */
  signedIn: boolean
  /** Laboratorio personal activo (id) o null. */
  personalId: string | null
  /** Todos los laboratorios personales creados (los archivados también). */
  personalIds: Set<string>
  /** Si se define, sustituye las respuestas de /lab/me (p. ej. un 401 de caducidad). */
  onPersonalLab: (() => Response) | null
}

/** Respuesta por defecto del tutor falso: sugerencias, recomendación o explicación de error. */
export function defaultTutorReply(suffix: string): Response {
  if (suffix === '/tutor/suggestions') return jsonResponse(tutorSuggestions())
  if (suffix === '/tutor/explain-error') {
    return jsonResponse(
      tutorResponse({
        response_type: 'error_explanation',
        title: 'Explicación del error',
        message: 'No existe esa carpeta.',
        command: null,
        can_insert: false,
      }),
    )
  }
  return jsonResponse(tutorResponse())
}

const INITIAL_ENTRIES: FakeEntry[] = [
  { name: 'descargas', type: 'directory' },
  { name: 'documentos', type: 'directory' },
  { name: 'notas.txt', type: 'file' },
  { name: 'readme.txt', type: 'file' },
]

/**
 * Backend falso del laboratorio sobre `fetch`. Implementa lo mínimo de
 * mkdir/rm/cd/ls/clear para probar el flujo completo del frontend.
 */
export function mockLabBackend(): FakeLabBackend {
  let created = 0
  const backend: FakeLabBackend = {
    fetch: vi.fn(),
    sessions: new Map(),
    entries: INITIAL_ENTRIES.map((entry) => ({ ...entry })),
    cwd: HOME,
    calls: [],
    onExecute: null,
    onTutor: null,
    offline: false,
    signedIn: false,
    personalId: null,
    personalIds: new Set<string>(),
    onPersonalLab: null,
  }

  const handler = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = new URL(String(input))
    const path = url.pathname.replace('/api/v1', '')
    const method = init?.method ?? 'GET'
    const headers = (init?.headers ?? {}) as Record<string, string>
    const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    backend.calls.push({ method, path, headers, body })

    if (backend.offline) throw new TypeError('Failed to fetch')
    if (path === '/health') return jsonResponse(healthyResponse)
    if (path === '/lab/commands') return jsonResponse({ commands: COMMANDS })
    if (path === '/auth/me') {
      return backend.signedIn ? jsonResponse(authResponse()) : NOT_AUTHENTICATED()
    }
    if (path === '/auth/logout' && method === 'POST') {
      backend.signedIn = false
      return new Response(null, { status: 204 })
    }

    if (path === '/lab/me') {
      if (!backend.signedIn) return NOT_AUTHENTICATED()
      if (backend.onPersonalLab) return backend.onPersonalLab()
      if (method === 'GET') {
        if (backend.personalId === null) {
          return jsonResponse({ detail: { code: 'personal_lab_not_found', message: 'Aún no tienes laboratorio' } }, 404)
        }
        return jsonResponse(sessionState(backend.personalId, backend.cwd))
      }
      if (method === 'POST') {
        if (backend.personalId !== null) return jsonResponse(sessionState(backend.personalId, backend.cwd))
        created += 1
        const id = `pers-${created}`
        backend.personalIds.add(id)
        backend.personalId = id
        backend.entries = INITIAL_ENTRIES.map((entry) => ({ ...entry }))
        backend.cwd = HOME
        return jsonResponse(sessionState(id, backend.cwd), 201)
      }
    }

    if (path === '/lab/sessions' && method === 'POST') {
      created += 1
      const id = `sess-${created}`
      const token = `tok-${created}`
      backend.sessions.set(id, token)
      backend.entries = INITIAL_ENTRIES.map((entry) => ({ ...entry }))
      backend.cwd = HOME
      return jsonResponse(sessionCreated(id, token), 201)
    }

    const match = /^\/lab\/sessions\/([^/]+)(\/.*)?$/.exec(path)
    if (!match) return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
    const id = decodeURIComponent(match[1] ?? '')
    const suffix = match[2] ?? ''

    if (backend.personalIds.has(id)) {
      // Laboratorio personal: cookie y CSRF, nunca X-Lab-Token.
      if (!backend.signedIn) return NOT_AUTHENTICATED()
      if (id !== backend.personalId) {
        return jsonResponse({ detail: { code: 'lab_session_not_found', message: 'La sesión no existe' } }, 404)
      }
      return sessionRoute(backend, id, suffix, method, body)
    }

    const token = headers['X-Lab-Token']
    if (!token) return jsonResponse({ detail: { code: 'lab_token_missing', message: 'Falta el token' } }, 401)
    if (!backend.sessions.has(id)) {
      return jsonResponse({ detail: { code: 'lab_session_not_found', message: 'La sesión no existe' } }, 404)
    }
    if (backend.sessions.get(id) !== token) {
      return jsonResponse({ detail: { code: 'lab_token_invalid', message: 'Token no válido' } }, 403)
    }

    if (suffix === '/claim' && method === 'POST') {
      if (!backend.signedIn) return NOT_AUTHENTICATED()
      const replaceActive = (body as { replace_active?: boolean } | undefined)?.replace_active === true
      if (backend.personalId !== null && backend.personalId !== id && !replaceActive) {
        return jsonResponse({ detail: { code: 'personal_lab_exists', message: 'Ya tienes un laboratorio personal' } }, 409)
      }
      // El token anónimo deja de valer y el laboratorio pasa a ser personal (el anterior se archiva).
      backend.sessions.delete(id)
      backend.personalIds.add(id)
      backend.personalId = id
      return jsonResponse(sessionState(id, backend.cwd))
    }

    return sessionRoute(backend, id, suffix, method, body)
  }

  backend.fetch.mockImplementation(handler)
  vi.stubGlobal('fetch', backend.fetch)
  return backend
}

/** Rutas de una sesión ya autorizada (anónima o personal). */
function sessionRoute(
  backend: FakeLabBackend,
  id: string,
  suffix: string,
  method: string,
  body: unknown,
): Response | Promise<Response> {
  if (suffix === '' && method === 'GET') return jsonResponse(sessionState(id, backend.cwd))
  if (suffix === '/filesystem') return jsonResponse(filesystem(backend.cwd, backend.entries))
  if (suffix === '/history') return jsonResponse({ total: 0, limit: 50, offset: 0, items: [] })
  if (suffix === '/reset' && method === 'POST') {
    backend.entries = INITIAL_ENTRIES.map((entry) => ({ ...entry }))
    backend.cwd = HOME
    return jsonResponse(sessionState(id))
  }
  if (suffix === '/execute' && method === 'POST') {
    const command = (body as { command: string }).command
    if (backend.onExecute) return backend.onExecute(command)
    return jsonResponse(runFake(backend, command))
  }
  if (suffix.startsWith('/tutor/')) {
    if (backend.onTutor) return backend.onTutor(suffix, body)
    return defaultTutorReply(suffix)
  }
  return jsonResponse({ detail: { code: 'not_found', message: 'No encontrado' } }, 404)
}

function runFake(backend: FakeLabBackend, command: string): LabExecuteResponse {
  const [name = '', ...args] = command.trim().split(/\s+/)
  const previous = backend.cwd
  const base = { command, parsed: { name, args }, previous_directory: previous }
  const done = (overrides: Partial<LabExecuteResponse>) =>
    executeResponse({
      ...base,
      current_directory: backend.cwd,
      prompt_path: promptFor(backend.cwd),
      ...overrides,
    })

  switch (name) {
    case 'mkdir':
      for (const arg of args) backend.entries.push({ name: arg, type: 'directory' })
      return done({ filesystem_changed: true })
    case 'rm': {
      const target = args[0] ?? ''
      const index = backend.entries.findIndex((entry) => entry.name === target)
      if (index === -1) {
        return done({
          success: false,
          status: 'invalid_operation',
          exit_code: 1,
          stderr: `rm: no se puede borrar '${target}': No existe el archivo o el directorio`,
        })
      }
      backend.entries.splice(index, 1)
      return done({ filesystem_changed: true })
    }
    case 'cd':
      backend.cwd = args[0] ? `${HOME}/${args[0]}` : HOME
      return done({})
    case 'ls':
      return done({
        stdout: backend.entries.map((entry) => (entry.type === 'directory' ? `${entry.name}/` : entry.name)).join('\n'),
      })
    case 'clear':
      return done({ clear_terminal: true })
    default:
      return done({
        success: false,
        status: 'unknown_command',
        exit_code: 127,
        parsed: null,
        stderr: `${name}: orden no encontrada. Escribe help para ver los comandos disponibles.`,
      })
  }
}
