export const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1'

export interface AppEnv {
  /** URL base de la API, sin barra final. */
  readonly apiBaseUrl: string
  /** true si VITE_API_BASE_URL no estaba definida y se usa el valor por defecto. */
  readonly usingDefaultApiBaseUrl: boolean
}

/**
 * Valida y normaliza la URL base de la API.
 * Lanza un Error si el valor no es una URL http(s) válida.
 */
export function parseApiBaseUrl(raw: string | undefined): { url: string; isDefault: boolean } {
  const value = raw?.trim()
  if (!value) {
    return { url: DEFAULT_API_BASE_URL, isDefault: true }
  }

  let parsed: URL
  try {
    parsed = new URL(value)
  } catch {
    throw new Error(`VITE_API_BASE_URL no es una URL válida: "${value}"`)
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`VITE_API_BASE_URL debe usar http o https: "${value}"`)
  }

  return { url: value.replace(/\/+$/, ''), isDefault: false }
}

const apiBase = parseApiBaseUrl(import.meta.env.VITE_API_BASE_URL)

if (apiBase.isDefault && import.meta.env.DEV) {
  console.warn(
    `[RootQuest] VITE_API_BASE_URL no está definida; se usa ${DEFAULT_API_BASE_URL}. ` +
      'Copia frontend/.env.example a frontend/.env.',
  )
}

export const env: AppEnv = Object.freeze({
  apiBaseUrl: apiBase.url,
  usingDefaultApiBaseUrl: apiBase.isDefault,
})
