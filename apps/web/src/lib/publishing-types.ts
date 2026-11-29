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

export type Readiness = {
  ready: boolean
  checks: ReadinessCheck[]
  blockers: string[]
  warnings: string[]
  publishing_supported: boolean
  note: string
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
