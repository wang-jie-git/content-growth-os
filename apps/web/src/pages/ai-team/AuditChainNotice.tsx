import { Card } from '../../components/ui/primitives'

export type AuditChainKind = 'knowledge' | 'feedback' | 'usage'

export type AuditChainNoticeData = {
  title: string
  summary: string
  boundaries: string[]
}

const AUDIT_CHAIN_NOTICES: Record<AuditChainKind, AuditChainNoticeData> = {
  knowledge: {
    title: '只读审计链路 · Knowledge & Memory',
    summary: '这里展示任务快照中实际带入的来源引用与检索模式；经验审批、归档与冲突裁决仍在经验库由人工完成。',
    boundaries: [
      '引用进入上下文 ≠ 模型采纳或遵循',
      '有界字面检索 ≠ 语义理解',
      '冲突证据只提示，不自动裁决',
    ],
  },
  feedback: {
    title: '只读审计链路 · 人工反馈',
    summary: '这里按 Agent 与版本汇总人工反馈和引用判断；无版本快照的旧任务单独计数，不拼进版本趋势。',
    boundaries: [
      '观察性人工证据 ≠ 质量分或因果采纳率',
      '不训练模型、不修改 prompt',
      '不参与自动晋升或部署门禁',
    ],
  },
  usage: {
    title: '只读审计链路 · 用量与成本',
    summary: '这里只统计实际 provider 调用，以及显式价格表能够计价的部分；成本是观察值，不是供应商账单。',
    boundaries: [
      '未计价 ≠ $0',
      '不是供应商账单',
      '不自动限流、不自动调节预算',
    ],
  },
}

export function auditChainNotice(kind: AuditChainKind): AuditChainNoticeData {
  return AUDIT_CHAIN_NOTICES[kind]
}

export function AuditChainNotice({ kind }: { kind: AuditChainKind }) {
  const notice = auditChainNotice(kind)
  return (
    <Card className="border-gold-400/20 bg-gold-400/5 p-3.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-[13px] font-medium text-gold-400">{notice.title}</h2>
        <span className="rounded-full border border-ink-700 px-2 py-0.5 text-[10.5px] text-fg-muted">只读</span>
      </div>
      <p className="mt-1.5 text-[12px] leading-relaxed text-mist-300">{notice.summary}</p>
      <ul className="mt-2 flex flex-wrap gap-1.5">
        {notice.boundaries.map((boundary) => (
          <li key={boundary} className="rounded border border-ink-700 bg-ink-950/40 px-2 py-0.5 text-[11px] text-fg-muted">
            {boundary}
          </li>
        ))}
      </ul>
    </Card>
  )
}
