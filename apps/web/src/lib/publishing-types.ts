/** Phase 7 types — mirrors apps/api/app/domains/publishing/schemas.py */

export type Asset = {
  id: string
  filename: string
  mime_type: string | null
  size_bytes: number | null
  asset_type: string
  tags: string[]
  source: string | null
  usage_rights_notes: string | null
  project_id: string | null
  content_id: string | null
  created_at: string
}

export type ReadinessCheck = {
  key: string
  label: string
  ok: boolean
  detail: string
  blocking: boolean
}

export type PlatformCopy = {
  task_id: string
  title: string
  caption: string
  cover_text: string
  hashtags: string[]
  platform_notes: string[]
  guidance_stale: boolean
  summary: string
}

export type Readiness = {
  ready: boolean
  checks: ReadinessCheck[]
  blockers: string[]
  warnings: string[]
  publishing_supported: boolean
  note: string
  platform: string
  connector_configured: boolean
  connector_id: string | null
  platform_copy: PlatformCopy | null
}

export type CalendarEntry = {
  content_id: string
  title: string
  platform: string
  status: string
  project_id: string
  kind: 'shoot' | 'publish' | 'published'
  at: string
}

export const KIND_LABELS: Record<string, string> = {
  shoot: '拍摄',
  publish: '计划发布',
  published: '已发布',
}

export const KIND_TONE: Record<string, string> = {
  shoot: 'text-gold-400',
  publish: 'text-mist-200',
  published: 'text-moss-400',
}

export const ASSET_TYPE_LABELS: Record<string, string> = {
  image: '图片',
  video: '视频',
  audio: '音频',
  document: '文档',
  other: '其他',
}

export function formatBytes(n: number | null): string {
  if (!n) return '—'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

/* ---------------------------------------------------------------- publish requests
 * Mirrors app/domains/publishing/schemas.py. `status` is owned by the server: nothing
 * here is ever sent back to move it. `sent` in ExecuteResult is the only field worth
 * trusting that something actually left the system.
 */

export type PublishRequestStatus = 'proposed' | 'approved' | 'sent' | 'blocked' | 'cancelled' | 'expired'

export type PublishRequest = {
  id: string
  content_id: string
  platform: string
  status: PublishRequestStatus
  payload_json: Record<string, unknown>
  readiness_json: Readiness | null
  scheduled_for: string | null
  approved_at: string | null
  executed_at: string | null
  external_receipt: string | null
  error_code: string | null
  error_message: string | null
  expires_at: string
  note: string | null
  created_at: string
}

export type ExecuteResult = {
  mode: 'dry_run' | string
  sent: boolean
  connector: string | null
  would_send: Record<string, unknown>
  blockers: string[]
  request: PublishRequest
}

export const REQUEST_STATUS_LABELS: Record<PublishRequestStatus, string> = {
  proposed: '待审批',
  approved: '已批准，待执行',
  sent: '已发出',
  blocked: '被拦截，没有发出',
  cancelled: '已撤回',
  expired: '已过期',
}

export const REQUEST_STATUS_TONE: Record<PublishRequestStatus, string> = {
  proposed: 'text-gold-400',
  approved: 'text-moss-400',
  sent: 'text-moss-400',
  blocked: 'text-ember-400',
  cancelled: 'text-fg-muted',
  expired: 'text-fg-muted',
}
