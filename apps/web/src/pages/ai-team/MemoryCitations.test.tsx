import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MemoryCitations } from './MemoryCitations'
import { parseMemoryCitation } from './memory-citations'

describe('task memory citations', () => {
  it('rejects malformed or legacy section summaries', () => {
    expect(parseMemoryCitation(undefined)).toBeNull()
    expect(parseMemoryCitation({ knowledge: [{ id: 'legacy' }] })).toBeNull()
    expect(parseMemoryCitation('text')).toBeNull()
  })

  it('renders the bounded citations and the omission count without claiming adoption', () => {
    const summary = parseMemoryCitation({
      items: [
        {
          id: 'k-1',
          title: '通勤裤配色经验',
          scope_type: 'workspace',
          category: 'creative',
          confidence: 'medium',
          source_type: 'manual',
          approved_at: '2026-12-01T00:00:00+00:00',
          expires_at: null,
        },
      ],
      total_available: 9,
      not_included: 8,
      truncated: false,
      ranking_query: '通勤裤',
      retrieval: 'lexical',
    })!
    const html = renderToStaticMarkup(<MemoryCitations summary={summary} />)
    expect(html).toContain('来源引用 1 条，另有 8 条未带入')
    expect(html).toContain('通勤裤配色经验')
    expect(html).toContain('不代表模型实际采纳或遵循')
    expect(html).toContain('不是语义搜索')
    expect(html).toContain('长期')
  })

  it('does not invent an omission count when the scan window was exceeded', () => {
    const summary = parseMemoryCitation({
      items: [],
      total_available: 100,
      not_included: null,
      truncated: true,
    })!
    const html = renderToStaticMarkup(<MemoryCitations summary={summary} />)
    expect(html).toContain('数量未统计')
    expect(html).not.toContain('另有 0 条')
  })
})
