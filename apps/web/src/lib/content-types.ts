/** Content Studio types — mirrors apps/api/app/domains/content/schemas.py */

import type { Page } from './api-client'

export type ScriptSectionImage = {
  asset_id: string
  filename?: string
  alt?: string
  caption?: string
}

export type ScriptSection = {
  beat: string
  seconds: number
  voiceover: string
  visual: string
  on_screen_text: string
  images?: ScriptSectionImage[]
}

export type ContentJson = {
  title: string
  hook: string
  outline: string[]
  script_sections: ScriptSection[]
  voiceover: string
  on_screen_text: string[]
  hashtags: string[]
  caption: string
  cta: string
  notes: string
  target_duration_seconds: number
}

export type Content = {
  id: string
  project_id: string
  topic_id: string | null
  pillar_id: string | null
  title: string
  content_type: string
  platform: string
  objective: string
  status: string
  current_version_id: string | null
  planned_shoot_at: string | null
  planned_publish_at: string | null
  actual_published_at: string | null
  created_at: string
}

export type ContentVersion = {
  id: string
  content_id: string
  version: number
  content_json: ContentJson
  plain_text: string | null
  change_summary: string | null
  source: string
  task_id: string | null
  created_at: string
}

export type Readiness = {
  ready: boolean
  blockers: string[]
  warnings: string[]
  placeholders: string[]
  section_count: number
  duration: number
}

export type ContentDetail = {
  content: Content
  topic_title: string | null
  current_version: ContentVersion | null
  versions_count: number
  readiness: Readiness | null
}

export type ScriptDiffItem = { key: string; label: string; before: unknown; after: unknown }

/** Only the fields a variant needs to be compared before it becomes a new version. */
export type ScriptVariant = {
  label: string
  angle: string
  title: string
  hook: string
  script_sections: ScriptSection[]
  cta: string
  notes: string
}

export type AiActionKind =
  | 'rewrite_section'
  | 'strengthen_hook'
  | 'shorten'
  | 'add_evidence_placeholder'
  | 'change_tone'
  | 'rewrite_cta'

export const CONTENT_STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  ready: '待生产',
  in_production: '生产中',
  production_ready: '已拍完',
  review: '待审核',
  revision_requested: '退回修改',
  approved: '已批准',
  scheduled: '已排期',
  published: '已发布',
  analyzed: '已复盘',
  archived: '已归档',
}

export const CONTENT_STATUS_TONE: Record<string, string> = {
  draft: 'queued',
  ready: 'queued',
  in_production: 'running',
  production_ready: 'running',
  review: 'running',
  revision_requested: 'failed',
  approved: 'succeeded',
  scheduled: 'succeeded',
  published: 'succeeded',
  analyzed: 'succeeded',
  archived: 'cancelled',
}

export const NEXT_STATUS: Record<string, { to: string; label: string }[]> = {
  draft: [{ to: 'ready', label: '标记为待生产' }],
  ready: [{ to: 'in_production', label: '开始生产' }],
  in_production: [{ to: 'production_ready', label: '拍摄完成' }],
  production_ready: [{ to: 'review', label: '送审' }],
  review: [
    { to: 'approved', label: '批准' },
    { to: 'revision_requested', label: '退回修改' },
  ],
  revision_requested: [{ to: 'draft', label: '回到草稿' }],
  approved: [{ to: 'scheduled', label: '排期' }, { to: 'published', label: '标记已发布' }],
  scheduled: [{ to: 'published', label: '标记已发布' }],
}

export const EMPTY_CONTENT: ContentJson = {
  title: '',
  hook: '',
  outline: [],
  script_sections: [],
  voiceover: '',
  on_screen_text: [],
  hashtags: [],
  caption: '',
  cta: '',
  notes: '',
  target_duration_seconds: 0,
}

/** Review records are always bound to one content version; `null` version is legacy data. */
export type ReviewDecision = 'approved' | 'needs_revision' | 'rejected'
export type ReviewType = 'brand' | 'quality' | 'factuality' | 'safety' | 'user'

export type ReviewFinding = {
  kind?: 'finding' | 'revision_priority' | 'blocking_issue' | 'scores' | 'strengths'
  text?: string
  scores?: Record<string, number>
  items?: string[]
}

export type Review = {
  id: string
  content_id: string
  version_id: string | null
  reviewer_user_id: string | null
  review_type: ReviewType | string
  score: number | null
  findings: ReviewFinding[]
  decision: ReviewDecision | string
  notes: string | null
  created_at: string
}

export type ReviewSummary = {
  current_version_id: string | null
  latest: Review | null
  approval_ready: boolean
  approval_blockers: string[]
}

export type ReviewList = Page<Review> & { summary: ReviewSummary }

export const REVIEW_DECISION_LABELS: Record<string, string> = {
  approved: '通过',
  needs_revision: '需修改',
  rejected: '拒绝',
}
