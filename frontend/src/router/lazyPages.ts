import { lazy } from 'react'

/**
 * Páginas con carga diferida. La misión activa usa la terminal (xterm), así que,
 * como el laboratorio, solo se descarga al abrirla.
 */
export const LazyMisionActivaPage = lazy(() =>
  import('../pages/MisionActivaPage.tsx').then((module) => ({ default: module.MisionActivaPage })),
)

/** Reto de clase en curso: también usa la terminal, así que se carga al abrirlo. */
export const LazyRetoActivoPage = lazy(() =>
  import('../pages/RetoActivoPage.tsx').then((module) => ({ default: module.RetoActivoPage })),
)

/** Panel de la clase (gráficas del docente) y constructor de retos: se cargan al abrirlos. */
export const LazyClaseDetallePage = lazy(() =>
  import('../pages/ClaseDetallePage.tsx').then((module) => ({ default: module.ClaseDetallePage })),
)
export const LazyRetoEditorPage = lazy(() =>
  import('../pages/RetoEditorPage.tsx').then((module) => ({ default: module.RetoEditorPage })),
)
