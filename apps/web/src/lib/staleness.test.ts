import { describe, expect, it } from 'vitest'
import { indexByObject, staleMarksFromError, type StaleMark } from './staleness'

function mark(overrides: Partial<StaleMark> = {}): StaleMark {
  return {
    id: 'm-1',
    event_id: 'e-1',
    object_type: 'content',
    object_id: 'c-1',
    reason: '基于品牌 DNA v1 生成，品牌已升级到 v2，需重新核对',
    status: 'needs_recheck',
    detected_at: '2026-12-17T00:00:00Z',
    cleared_at: null,
    cleared_by: null,
    cleared_basis: null,
    event_summary: '品牌 DNA 升级 v1 → v2',
    ...overrides,
  }
}

describe('stale mark indexing', () => {
  it('groups multiple marks on the same object', () => {
    const index = indexByObject([mark(), mark({ id: 'm-2', event_id: 'e-2' }), mark({ id: 'm-3', object_id: 'c-2' })])
    expect(index.get('c-1')?.map((m) => m.id)).toEqual(['m-1', 'm-2'])
    expect(index.get('c-2')?.map((m) => m.id)).toEqual(['m-3'])
  })

  it('returns an empty index for missing data so lists never crash', () => {
    expect(indexByObject(undefined).size).toBe(0)
    expect(indexByObject([]).size).toBe(0)
  })
})

describe('staleMarksFromError', () => {
  it('reads the marks out of a 409 body', () => {
    const error = { details: { stale_marks: [mark()] } }
    expect(staleMarksFromError(error)).toHaveLength(1)
  })

  it('stays empty for unrelated errors', () => {
    expect(staleMarksFromError(new Error('boom'))).toEqual([])
    expect(staleMarksFromError({ details: { blockers: ['x'] } })).toEqual([])
    expect(staleMarksFromError(undefined)).toEqual([])
  })
})
