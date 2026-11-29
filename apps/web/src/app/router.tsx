import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom'
import { AppShell } from './layouts/AppShell'
import { RequireAuth } from './layouts/RequireAuth'
import { LoginPage } from '../pages/login/LoginPage'
import { DashboardPage } from '../pages/dashboard/DashboardPage'
import { AiTeamPage } from '../pages/ai-team/AiTeamPage'
import { SettingsPage } from '../pages/settings/SettingsPage'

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
      { path: 'ai-team/*', element: <AiTeamPage /> },
      { path: 'settings', element: <SettingsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])

export function RouterRoot() {
  return <RouterProvider router={router} />
}
