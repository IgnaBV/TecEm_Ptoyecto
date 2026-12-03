import { Suspense } from 'react'
import { LoadingScreen } from '../components/ui/LoadingScreen.tsx'
import { Outlet, type RouteObject } from 'react-router'
import { AuthProvider } from '../auth/AuthProvider.tsx'
import { RequireAuth } from '../auth/RequireAuth.tsx'
import { ROUTES } from '../config/navigation.ts'
import { AuthLayout } from '../layouts/AuthLayout.tsx'
import { MainLayout } from '../layouts/MainLayout.tsx'
import { ClasesPage } from '../pages/ClasesPage.tsx'
import { HomePage } from '../pages/HomePage.tsx'
import { LoginPage } from '../pages/LoginPage.tsx'
import { MisionesPage } from '../pages/MisionesPage.tsx'
import { NotFoundPage } from '../pages/NotFoundPage.tsx'
import { ProfilePage } from '../pages/ProfilePage.tsx'
import { ProgresoPage } from '../pages/ProgresoPage.tsx'
import { RankingPage } from '../pages/RankingPage.tsx'
import { RegisterPage } from '../pages/RegisterPage.tsx'
import { LazyClaseDetallePage, LazyMisionActivaPage, LazyRetoActivoPage, LazyRetoEditorPage } from './lazyPages.ts'

/** Definición de rutas (compartida por la app y los tests). */
export const routes: RouteObject[] = [
  {
    // La cuenta se comprueba una vez para toda la app (GET /auth/me).
    element: (
      <AuthProvider>
        <Outlet />
      </AuthProvider>
    ),
    children: [
      {
        path: ROUTES.home,
        element: <MainLayout />,
        children: [
          { index: true, element: <HomePage /> },
          {
            path: ROUTES.laboratorio.slice(1),
            // Carga diferida: xterm solo se descarga al abrir el laboratorio.
            lazy: async () => {
              const { LaboratorioPage } = await import('../pages/LaboratorioPage.tsx')
              return { Component: LaboratorioPage }
            },
          },
          { path: ROUTES.misiones.slice(1), element: <MisionesPage /> },
          {
            path: ROUTES.misionActiva.slice(1),
            element: (
              <RequireAuth>
                <Suspense
                  fallback={
                    <LoadingScreen label="Cargando la misión…" />
                  }
                >
                  <LazyMisionActivaPage />
                </Suspense>
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.clases.slice(1),
            element: (
              <RequireAuth>
                <ClasesPage />
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.clase.slice(1),
            element: (
              <RequireAuth>
                <Suspense fallback={<LoadingScreen label="Cargando la clase…" />}>
                  <LazyClaseDetallePage />
                </Suspense>
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.retoNuevo.slice(1),
            element: (
              <RequireAuth>
                <Suspense fallback={<LoadingScreen label="Cargando el constructor…" />}>
                  <LazyRetoEditorPage />
                </Suspense>
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.retoEditar.slice(1),
            element: (
              <RequireAuth>
                <Suspense fallback={<LoadingScreen label="Cargando el constructor…" />}>
                  <LazyRetoEditorPage />
                </Suspense>
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.retoIntento.slice(1),
            element: (
              <RequireAuth>
                <Suspense fallback={<LoadingScreen label="Cargando el reto…" />}>
                  <LazyRetoActivoPage />
                </Suspense>
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.ranking.slice(1),
            element: (
              <RequireAuth>
                <RankingPage />
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.progreso.slice(1),
            element: (
              <RequireAuth>
                <ProgresoPage />
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.perfil.slice(1),
            element: (
              <RequireAuth>
                <ProfilePage />
              </RequireAuth>
            ),
          },
          {
            path: ROUTES.laboratorioIA.slice(1),
            // Carga diferida: las gráficas y demos de IA solo se descargan al abrir la página.
            lazy: async () => {
              const { LaboratorioIAPage } = await import('../pages/LaboratorioIAPage.tsx')
              return { Component: LaboratorioIAPage }
            },
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
      {
        element: <AuthLayout />,
        children: [
          { path: ROUTES.acceso, element: <LoginPage /> },
          { path: ROUTES.registro, element: <RegisterPage /> },
        ],
      },
    ],
  },
]
