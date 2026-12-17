import { createBrowserRouter, Navigate, RouterProvider, useParams } from 'react-router-dom'
import { AppShell } from './layouts/AppShell'
import { RequireAuth } from './layouts/RequireAuth'
import { LoginPage } from '../pages/login/LoginPage'
import { ResetPasswordPage } from '../pages/login/ResetPasswordPage'
import { DashboardPage } from '../pages/dashboard/DashboardPage'
import { AiTeamPage } from '../pages/ai-team/AiTeamPage'
import { SettingsPage } from '../pages/settings/SettingsPage'
import { ConnectorsPage } from '../pages/settings/ConnectorsPage'
import { BrandsPage } from '../pages/brands/BrandsPage'
import { BrandDetailPage } from '../pages/brands/BrandDetailPage'
import { ProjectsPage } from '../pages/projects/ProjectsPage'
import { ContentListPage } from '../pages/content/ContentListPage'
import { ContentDetailPage } from '../pages/content/ContentDetailPage'
import { CalendarPage } from '../pages/calendar/CalendarPage'
import { AssetsPage } from '../pages/assets/AssetsPage'
import { AnalyticsPage } from '../pages/analytics/AnalyticsPage'
import { KnowledgePage } from '../pages/knowledge/KnowledgePage'
import { ProjectDetailPage } from '../pages/projects/ProjectDetailPage'

function ContentDetailWrap() {
  const { contentId } = useParams<{ contentId: string }>()
  return <ContentDetailPage contentId={contentId!} />
}

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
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
      { path: 'contents', element: <ContentListPage /> },
      { path: 'calendar', element: <CalendarPage /> },
      { path: 'assets', element: <AssetsPage /> },
      { path: 'analytics', element: <AnalyticsPage /> },
      { path: 'knowledge', element: <KnowledgePage /> },
      { path: 'contents/:contentId', element: <ContentDetailWrap /> },
      { path: 'projects/:projectId', element: <ProjectDetailPage /> },
      { path: 'ai-team/*', element: <AiTeamPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: 'settings/connectors', element: <ConnectorsPage /> },
    ],
  },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])

export function RouterRoot() {
  return <RouterProvider router={router} />
}
