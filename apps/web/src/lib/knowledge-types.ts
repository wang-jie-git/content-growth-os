/** Knowledge types — mirrors apps/api/app/domains/knowledge/schemas.py (ADR-0005) */

export type KnowledgeItem = {
  id: string
  scope_type: 'workspace' | 'brand' | 'project'
  scope_id: string | null
  category: string
  title: string
  body: string
  source_type: string
  source_ids: string[]
  confidence: string
  status: string
  expires_at: string | null
  approved_at: string | null
  created_at: string
}

export const SCOPE_LABELS: Record<string, string> = {
  workspace: '全工作区',
  brand: '单品牌',
  project: '单项目',
}

export const CATEGORY_LABELS: Record<string, string> = {
  brand: '品牌',
  audience: '受众',
  creative: '创意',
  production: '生产',
  performance: '表现',
}

export const STATUS_LABELS: Record<string, string> = {
  proposed: '待批准',
  approved: '已批准',
  rejected: '已拒绝',
  archived: '已归档',
}

export const SOURCE_LABELS: Record<string, string> = {
  insight: '来自洞察',
  review: '来自评审',
  content: '来自内容',
  manual: '人工录入',
}
