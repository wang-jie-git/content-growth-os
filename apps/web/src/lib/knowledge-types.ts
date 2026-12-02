/** Knowledge types — mirrors apps/api/app/domains/knowledge/schemas.py (ADR-0005 / ADR-0017) */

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
  /** ADR-0032: explicit vector coverage; never a promise that semantic search is enabled. */
  embedding_status?: 'ready' | 'missing' | 'stale' | 'unavailable' | 'not_eligible'
}

export type ProvenanceStatus =
  | 'resolved'
  | 'stale'
  | 'archived'
  | 'missing'
  | 'wrong_type'
  | 'cross_workspace'
  | 'manual'

export type KnowledgeInspection = {
  knowledge_id: string
  context_eligible: boolean
  provenance: {
    id: string | null
    status: ProvenanceStatus
    title: string | null
    detail: string | null
  }[]
  provenance_summary: {
    total: number
    resolved: number
    broken: number
    stale: number
    missing_source: boolean
  }
  replacement: { id: string; title: string; detail: string } | null
  conflicts: {
    rule: 'opposing_direction'
    severity: 'warning'
    other_id: string
    other_title: string
    mine: string
    other: string
    detail: string
  }[]
  checked_at: string
}

export const PROVENANCE_LABELS: Record<ProvenanceStatus, string> = {
  resolved: '可追溯',
  stale: '来源已失效',
  archived: '来源已归档',
  missing: '断链',
  wrong_type: 'ID 无法解析',
  cross_workspace: '跨工作区，不解析',
  manual: '人工录入',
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

/** §27.10 durable/temporary memory lifecycle (ADR-0031). */
export type MemoryItem = {
  id: string
  memory_type: 'working' | 'project' | 'brand' | 'production' | 'growth'
  scope_type: 'workspace' | 'brand' | 'project'
  scope_id: string | null
  title: string
  content: string
  provenance: Record<string, unknown>
  confidence: string
  approval_status: 'proposed' | 'approved' | 'rejected' | 'expired'
  reviewed_at: string | null
  expires_at: string | null
  source_task_id: string | null
  created_at: string
  embedding_status?: 'ready' | 'missing' | 'stale' | 'unavailable' | 'not_eligible'
}

export const MEMORY_TYPE_LABELS: Record<MemoryItem['memory_type'], string> = {
  working: '临时工作记忆',
  project: '项目记忆',
  brand: '品牌记忆',
  production: '生产记忆',
  growth: '增长记忆',
}

export const EMBEDDING_STATUS_LABELS: Record<NonNullable<KnowledgeItem['embedding_status']>, string> = {
  ready: '语义向量就绪',
  missing: '待生成向量',
  stale: '向量已过期',
  unavailable: '语义检索未启用',
  not_eligible: '不参与语义检索',
}

export const MEMORY_STATUS_LABELS: Record<MemoryItem['approval_status'], string> = {
  proposed: '待批准',
  approved: '已批准',
  rejected: '已拒绝',
  expired: '已过期/归档',
}
