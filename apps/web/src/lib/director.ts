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
