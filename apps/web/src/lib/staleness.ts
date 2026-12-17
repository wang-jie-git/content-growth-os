/**
 * Stale marks (ADR-0042 redline 12): what an external change invalidated.
 *
 * One workspace-wide fetch, indexed by object id, so a list page needs one request and
 * not one per row. Clearing is always one mark at a time with a stated basis — the API
 * has no bulk clear on purpose, and neither does this module.
 */

import { useQuery, useQueryClient } from '@tanstack/react-query'
import { request } from './api-client'

export type StaleMark = {
  id: string
  event_id: string
  object_type: 'project_strategy' | 'content'
  object_id: string
  reason: string | null
  status: 'needs_recheck' | 'cleared'
  detected_at: string
  cleared_at: string | null
  cleared_by: string | null
  cleared_basis: string | null
  event_summary: string | null
}

export const STALE_QUERY_KEY = 'stale-marks'

export function useStaleMarks(ws: string | null) {
  return useQuery({
    queryKey: [STALE_QUERY_KEY, ws],
    enabled: Boolean(ws),
    queryFn: () => request<StaleMark[]>(`/api/v1/workspaces/${ws}/stale-marks`, { params: { status: 'needs_recheck' } }),
  })
}

/** Open marks indexed by object id, for O(1) lookup while rendering a list. */
export function indexByObject(marks: StaleMark[] | undefined): Map<string, StaleMark[]> {
  const out = new Map<string, StaleMark[]>()
  for (const mark of marks ?? []) {
    out.set(mark.object_id, [...(out.get(mark.object_id) ?? []), mark])
  }
  return out
}

export function useClearStaleMark(ws: string | null) {
  const qc = useQueryClient()
  return async (markId: string, basis: string) => {
    const cleared = await request<StaleMark>(`/api/v1/workspaces/${ws}/stale-marks/${markId}/clear`, {
      method: 'POST',
      body: { basis },
    })
    await qc.invalidateQueries({ queryKey: [STALE_QUERY_KEY, ws] })
    return cleared
  }
}

/**
 * Pull the stale marks out of a 409 body so a rejected approval can explain itself.
 * Returns an empty list for any other error, so callers can stay simple.
 */
export function staleMarksFromError(error: unknown): StaleMark[] {
  const details = (error as { details?: Record<string, unknown> })?.details
  const marks = details?.stale_marks
  return Array.isArray(marks) ? (marks as StaleMark[]) : []
}
