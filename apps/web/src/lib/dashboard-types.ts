/** Workspace dashboard (blueprint §6.1) — mirrors apps/api/app/domains/dashboard/api.py */

export type DashboardProject = {
  id: string
  name: string
  status: string
  objective: string
  primary_platform: string
  start_date: string | null
  end_date: string | null
}

export type DashboardActionKind = 'overdue_publish' | 'needs_review' | 'in_production' | 'publish_preparation'

export type DashboardAction = {
  kind: DashboardActionKind
  content_id: string
  title: string
  at: string | null
}

export type DashboardContent = {
  id: string
  project_id: string
  title: string
  platform: string
  status: string
  updated_at: string
  latest_metric_views: number | null
}

export type DashboardInsight = {
  id: string
  title: string
  confidence: string
  created_at: string
  project_id: string | null
}

export type DashboardSummary = {
  taken_at: string
  active_projects: DashboardProject[]
  week: { start: string; published: number; upcoming_publishes: number }
  pipeline: Record<string, number>
  post_review: Record<string, number>
  next_actions: DashboardAction[]
  recent_contents: DashboardContent[]
  insight: DashboardInsight | null
}
