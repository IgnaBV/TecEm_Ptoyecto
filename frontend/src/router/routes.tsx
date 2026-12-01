import type { RouteObject } from 'react-router'
import { ROUTES } from '../config/navigation.ts'
import { MainLayout } from '../layouts/MainLayout.tsx'
import { HomePage } from '../pages/HomePage.tsx'
import { LaboratorioIAPage } from '../pages/LaboratorioIAPage.tsx'
import { LaboratorioPage } from '../pages/LaboratorioPage.tsx'
import { MisionesPage } from '../pages/MisionesPage.tsx'
import { NotFoundPage } from '../pages/NotFoundPage.tsx'
import { ProgresoPage } from '../pages/ProgresoPage.tsx'
import { RankingPage } from '../pages/RankingPage.tsx'

/** Definición de rutas (compartida por la app y los tests). */
export const routes: RouteObject[] = [
  {
    path: ROUTES.home,
    element: <MainLayout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: ROUTES.laboratorio.slice(1), element: <LaboratorioPage /> },
      { path: ROUTES.misiones.slice(1), element: <MisionesPage /> },
      { path: ROUTES.ranking.slice(1), element: <RankingPage /> },
      { path: ROUTES.progreso.slice(1), element: <ProgresoPage /> },
      { path: ROUTES.laboratorioIA.slice(1), element: <LaboratorioIAPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
