import { lazy } from 'react'

/**
 * Páginas con carga diferida. La misión activa usa la terminal (xterm), así que,
 * como el laboratorio, solo se descarga al abrirla.
 */
export const LazyMisionActivaPage = lazy(() =>
  import('../pages/MisionActivaPage.tsx').then((module) => ({ default: module.MisionActivaPage })),
)
