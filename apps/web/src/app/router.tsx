import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom'
import { AppShell } from './layouts/AppShell'
import { RequireAuth } from './layouts/RequireAuth'
import { LoginPage } from '../pages/login/LoginPage'
import { DashboardPage } from '../pages/dashboard/DashboardPage'
import { AiTeamPage } from '../pages/ai-team/AiTeamPage'
import { SettingsPage } from '../pages/settings/SettingsPage'
import { BrandsPage } from '../pages/brands/BrandsPage'
import { BrandDetailPage } from '../pages/brands/BrandDetailPage'
import { ProjectsPage } from '../pages/projects/ProjectsPage'
import { ProjectDetailPage } from '../pages/projects/ProjectDetailPage'

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: 'dashboard', element: <DashboardPage /> },
      { path: 'brands', element: <BrandsPage /> },
      { path: 'brands/:brandId', element: <BrandDetailPage /> },
      { path: 'projects', element: <ProjectsPage /> },
      { path: 'projects/:projectId', element: <ProjectDetailPage /> },
      { path: 'ai-team/*', element: <AiTeamPage /> },
      { path: 'settings', element: <SettingsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])

export function RouterRoot() {
  return <RouterProvider router={router} />
}
