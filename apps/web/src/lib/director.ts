import type { ApiError, DirectorProposal } from './api-client'

/** The server owns action semantics; this helper only builds the allowed request shape. */
export function proposalBody(action: string, objective: string, projectId: string, contentId?: string) {
  return {
    action,
    objective: objective.trim(),
    ...(projectId ? { project_id: projectId } : {}),
    ...(contentId ? { content_id: contentId } : {}),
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
