import type { ApiError, DirectorProposal } from './api-client'

/** The server owns action semantics; this helper only builds the allowed request shape. */
export function proposalBody(
  action: string,
  objective: string,
  projectId: string,
  contentId?: string,
  autoRevise = false,
) {
  return {
    action,
    objective: objective.trim(),
    ...(projectId ? { project_id: projectId } : {}),
    ...(contentId ? { content_id: contentId } : {}),
    // This flag is only meaningful for the server's bounded revision loop. The
    // backend rejects it on every other action; the UI offers it only there.
    ...(autoRevise && action === 'script_revision_loop' ? { auto_revise: true } : {}),
  }
}

export function proposalError(error: unknown): string {
  if (error && typeof error === 'object' && 'message' in error) {
    const details = (error as ApiError).details
    const allowed = details?.allowed_actions
    if (Array.isArray(allowed)) return `${String(error.message)}；可用动作：${allowed.join('、')}`
    return String(error.message)
  }
  return '未知错误'
}

export function isAwaitingApproval(proposal: DirectorProposal | undefined): boolean {
  return proposal?.status === 'awaiting_approval'
}

export type DynamicMode = 'auto' | 'content' | 'growth'

export type DynamicStep = {
  key: string
  label: string
  purpose: string
  agent_key: string
  task_type: string
  depends_on: string[]
  preflight: string
  missing_tools: string[]
}

export type DynamicDraft = {
  draft_id: string
  project_id: string
  mode: DynamicMode
  rationale: string
  steps: DynamicStep[]
  next_action: string
  next_action_label: string
  preflight: string
  facts: Record<string, unknown>
  warnings: string[]
  read_only: boolean
  creates_tasks: boolean
}

export type DynamicProposal = DirectorProposal & {
  draft_id: string
  steps: string[]
  step_details: DynamicStep[]
  preflight: string
  warnings: string[]
}

export const DYNAMIC_MODES: { key: DynamicMode; label: string; hint: string }[] = [
  { key: 'auto', label: '自动判断', hint: '按品牌、策略、选题、内容与发布数据选择下一步' },
  { key: 'content', label: '内容推进', hint: '聚焦当前内容的诊断、质检与排期' },
  { key: 'growth', label: '增长复盘', hint: '聚焦表现、诊断与单变量实验' },
]

export const DYNAMIC_FACT_LABELS: Record<string, string> = {
  project_status: '项目状态',
  brand_profile_approved: '品牌 DNA 已批准',
  strategy_status: '策略状态',
  topics: '选题数',
  contents: '内容数',
  published: '已发布数',
  topic_batches: '选题批次',
}

export function dynamicFactLabel(key: string, value: unknown): { label: string; value: string } {
  const label = DYNAMIC_FACT_LABELS[key] ?? key
  if (typeof value === 'boolean') return { label, value: value ? '是' : '否' }
  if (value === null || value === undefined) return { label, value: '无' }
  return { label, value: String(value) }
}

/** A single step can only be scheduled when it has no upstream dependencies. */
export function canCreateStandalone(step: DynamicStep, includeResearch = true): boolean {
  return step.depends_on.every((dep) => dep === 'research' && !includeResearch)
}

export function dynamicProposalBody(
  projectId: string,
  draftId: string,
  objective: string,
  mode: DynamicMode,
  includeResearch = true,
) {
  return {
    project_id: projectId,
    draft_id: draftId,
    objective: objective.trim(),
    mode,
    include_research: includeResearch,
  }
}

export function dynamicNodeBody(
  projectId: string,
  draftId: string,
  stepKey: string,
  objective: string,
  mode: DynamicMode,
  includeResearch = true,
) {
  return { ...dynamicProposalBody(projectId, draftId, objective, mode, includeResearch), step_key: stepKey }
}
