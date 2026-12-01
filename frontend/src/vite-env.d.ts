/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL base de la API del backend, p. ej. http://localhost:8000/api/v1 */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
