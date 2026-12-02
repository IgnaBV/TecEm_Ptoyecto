import { env } from '../config/env.ts'

export type ApiErrorKind = 'http' | 'network' | 'timeout' | 'aborted' | 'parse'

interface ApiErrorOptions {
  kind: ApiErrorKind
  url: string
  status?: number | null
  body?: unknown
  cause?: unknown
}

/** Error tipado para cualquier fallo al comunicarse con el backend. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** Código HTTP (solo cuando kind === 'http' o 'parse' con respuesta). */
  readonly status: number | null
  /** Cuerpo de la respuesta ya parseado, si lo había. */
  readonly body: unknown
  readonly url: string

  constructor(message: string, options: ApiErrorOptions) {
    super(message, { cause: options.cause })
    this.name = 'ApiError'
    this.kind = options.kind
    this.url = options.url
    this.status = options.status ?? null
    this.body = options.body
  }
}

/**
 * Token CSRF de la sesión de cuenta (contrato §5.3 y §8). Vive solo en memoria:
 * nunca se persiste en localStorage ni en ningún otro almacenamiento.
 */
let csrfToken: string | null = null

export const csrfStore = {
  get: (): string | null => csrfToken,
  set: (token: string): void => {
    csrfToken = token
  },
  clear: (): void => {
    csrfToken = null
  },
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  headers?: Record<string, string>
  /** Tiempo máximo en ms (por defecto DEFAULT_TIMEOUT_MS). */
  timeoutMs?: number
  /** Señal externa para cancelar la petición. */
  signal?: AbortSignal
}

export const DEFAULT_TIMEOUT_MS = 8000

export function buildUrl(baseUrl: string, path: string): string {
  const base = baseUrl.replace(/\/+$/, '')
  const suffix = path.startsWith('/') ? path : `/${path}`
  return `${base}${suffix}`
}

async function parseBody(response: Response, url: string): Promise<unknown> {
  if (response.status === 204) return null
  const text = await response.text()
  if (text.length === 0) return null
  const contentType = response.headers.get('content-type') ?? ''
  if (!contentType.includes('json')) return text
  try {
    return JSON.parse(text) as unknown
  } catch (cause) {
    throw new ApiError('La respuesta del servidor no es JSON válido', {
      kind: 'parse',
      url,
      status: response.status,
      cause,
    })
  }
}

/**
 * Petición HTTP centralizada contra el backend.
 * - Base URL desde VITE_API_BASE_URL (config/env.ts).
 * - Timeout mediante AbortController.
 * - Lanza ApiError ante errores HTTP, de red, timeout, cancelación o parseo.
 */
export async function apiRequest<T = unknown>(
  path: string,
  options: RequestOptions = {},
  baseUrl: string = env.apiBaseUrl,
): Promise<T> {
  const url = buildUrl(baseUrl, path)
  const { method = 'GET', body, headers = {}, timeoutMs = DEFAULT_TIMEOUT_MS, signal } = options

  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const onExternalAbort = () => controller.abort()
  if (signal?.aborted) controller.abort()
  signal?.addEventListener('abort', onExternalAbort, { once: true })

  // Las peticiones que cambian estado llevan el token CSRF de la sesión, si la hay.
  const csrf = method === 'GET' ? null : csrfStore.get()
  const init: RequestInit = {
    method,
    credentials: 'include',
    headers: {
      Accept: 'application/json',
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...(csrf ? { 'X-CSRF-Token': csrf } : {}),
      ...headers,
    },
    signal: controller.signal,
  }
  if (body !== undefined) {
    init.body = JSON.stringify(body)
  }

  try {
    let response: Response
    try {
      response = await fetch(url, init)
    } catch (cause) {
      if (timedOut) {
        throw new ApiError(`El servidor no respondió en ${timeoutMs} ms`, { kind: 'timeout', url, cause })
      }
      if (signal?.aborted) {
        throw new ApiError('Petición cancelada', { kind: 'aborted', url, cause })
      }
      throw new ApiError('No se pudo conectar con el servidor', { kind: 'network', url, cause })
    }

    const data = await parseBody(response, url)

    if (!response.ok) {
      throw new ApiError(`Error HTTP ${response.status}`, {
        kind: 'http',
        url,
        status: response.status,
        body: data,
      })
    }

    return data as T
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onExternalAbort)
  }
}

export const apiClient = {
  get: <T = unknown>(path: string, options: Omit<RequestOptions, 'method' | 'body'> = {}) =>
    apiRequest<T>(path, { ...options, method: 'GET' }),
  /** POST con cuerpo JSON opcional; admite cabeceras extra en `options.headers`. */
  post: <T = unknown>(path: string, body?: unknown, options: Omit<RequestOptions, 'method' | 'body'> = {}) =>
    apiRequest<T>(path, body === undefined ? { ...options, method: 'POST' } : { ...options, method: 'POST', body }),
  /** PATCH con cuerpo JSON. */
  patch: <T = unknown>(path: string, body?: unknown, options: Omit<RequestOptions, 'method' | 'body'> = {}) =>
    apiRequest<T>(path, body === undefined ? { ...options, method: 'PATCH' } : { ...options, method: 'PATCH', body }),
}
