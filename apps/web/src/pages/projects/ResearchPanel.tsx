import type { PlanNode } from '../../lib/project-types'

type Finding = { claim?: string; evidence?: string; source?: string | null; relevance?: string; confidence?: string }
type ResearchOutput = {
  mode?: string
  research_available?: boolean
  sources_used?: string[]
  findings?: Finding[]
  key_points?: string[]
  warnings?: string[]
  summary?: string
}

const MODE_COPY: Record<string, { label: string; tone: string; note: string }> = {
  grounded: { label: '有可靠来源', tone: 'text-moss-400 border-moss-400/30', note: '结论可引用下面列出的来源' },
  weak: { label: '来源薄弱', tone: 'text-gold-400 border-gold-400/30', note: '只能作为初步观察，不能当作平台事实' },
  none: { label: '无可用来源', tone: 'text-ember-400 border-ember-500/30', note: '本次检索没有找到可信来源，以下是头脑风暴，不是研究结论' },
}

export function ResearchPanel({ node }: { node: PlanNode }) {
  const out = (node.output_json ?? {}) as ResearchOutput
  const mode = out.mode ?? 'none'
  const copy = MODE_COPY[mode] ?? MODE_COPY.none
  return (
    <div className="mt-2 rounded-lg border border-ink-700 bg-ink-950/40 p-3">
      <div className="flex items-center gap-2 text-[12px]">
        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${copy.tone}`}>{copy.label}</span>
        <span className="text-fg-muted">{copy.note}</span>
      </div>
      {out.sources_used && out.sources_used.length > 0 ? (
        <ul className="mt-2 space-y-0.5 text-[12px] text-mist-300">
          {out.sources_used.slice(0, 5).map((u) => (
            <li key={u} className="truncate">
              · {u}
            </li>
          ))}
        </ul>
      ) : null}
      {out.findings && out.findings.length > 0 ? (
        <ul className="mt-2 space-y-1 text-[12px] text-mist-200">
          {out.findings.slice(0, 5).map((f, i) => (
            <li key={i}>
              · {f.claim}
              {f.source ? <span className="ml-1 text-fg-muted">（来源：{String(f.source).slice(0, 40)}）</span> : null}
              {f.confidence ? <span className="ml-1 text-fg-faint">[{f.confidence}]</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {out.warnings && out.warnings.length > 0 ? (
        <ul className="mt-2 space-y-0.5 text-[11.5px] text-gold-400">
          {out.warnings.slice(0, 3).map((w, i) => (
            <li key={i}>⚠ {w}</li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
