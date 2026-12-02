import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AuditChainNotice, auditChainNotice } from './AuditChainNotice'

describe('AI team audit chain notices', () => {
  it('keeps each evidence source tied to its exact boundary', () => {
    const knowledge = renderToStaticMarkup(<AuditChainNotice kind="knowledge" />)
    expect(knowledge).toContain('引用进入上下文 ≠ 模型采纳或遵循')
    expect(knowledge).toContain('冲突证据只提示，不自动裁决')

    const feedback = renderToStaticMarkup(<AuditChainNotice kind="feedback" />)
    expect(feedback).toContain('观察性人工证据 ≠ 质量分或因果采纳率')
    expect(feedback).toContain('不参与自动晋升或部署门禁')

    const usage = renderToStaticMarkup(<AuditChainNotice kind="usage" />)
    expect(usage).toContain('未计价 ≠ $0')
    expect(usage).toContain('不自动限流、不自动调节预算')
  })

  it('does not turn observational evidence into a quality gate', () => {
    for (const kind of ['knowledge', 'feedback', 'usage'] as const) {
      const notice = auditChainNotice(kind)
      expect(notice.boundaries.length).toBe(3)
      expect(JSON.stringify(notice)).not.toContain('线上模型质量')
      expect(JSON.stringify(notice)).not.toContain('通过线上模型质量')
    }
  })
})
