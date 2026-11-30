/**
 * 「AI 会看到什么」的可读视图。
 *
 * 这一块存在的理由很具体：让使用者确认 AI 到底拿到了哪些品牌信息，有没有被隐瞒。
 * 但用 JSON 表达这件事，对非技术使用者等于没有表达——JSON 能证明「没有隐藏字段」，
 * 却证明不了「AI 知道你的定位是什么」。
 *
 * 所以按段落分成区块：有的显示内容，空的明确写「AI 不知道」——这比一串 null 有用。
 * 原始 JSON 保留在下方折叠区，验证「没有隐藏字段」时仍然可用。
 */
import { Card } from '../../components/ui/primitives'
import { SECTION_LABELS, identityLabel, type Dna } from '../../lib/brand-types'
import { RawJson } from '../ai-team/OutputSummary'

type Ctx = {
  brand?: { name?: string; description?: string | null; industry?: string | null; website?: string | null }
  facts?: Record<string, unknown>
  interview?: { question: string; answer: string }[]
  current_dna?: Partial<Dna> | null
  current_dna_version?: number | null
  missing_sections?: string[]
}

function Section({ title, empty, children }: { title: string; empty?: string; children?: React.ReactNode }) {
  return (
    <div className="border-t border-ink-800 py-2.5 first:border-t-0 first:pt-0">
      <p className="text-[12px] text-fg-muted">{title}</p>
      {children ?? <p className="mt-1 text-[12.5px] text-fg-faint">{empty ?? '（空）'}</p>}
    </div>
  )
}

function AsList({ items }: { items: string[] }) {
  if (!items.length) return null
  return (
    <ul className="mt-1 space-y-0.5 text-[12.5px] text-mist-200">
      {items.map((x, i) => (
        <li key={i}>· {x}</li>
      ))}
    </ul>
  )
}

const asStrings = (v: unknown): string[] =>
  Array.isArray(v) ? v.map((x) => String(x)).filter(Boolean) : typeof v === 'string' && v ? [v] : []

export function ContextList({ context }: { context?: Ctx | null }) {
  if (!context) return <p className="mt-3 text-[12.5px] text-fg-muted">还没有正式版本，AI 暂时看不到品牌信息。</p>

  const brand = context.brand ?? {}
  const dna = context.current_dna ?? {}
  const interview = context.interview ?? []
  const facts = Object.entries(context.facts ?? {}).filter(([, v]) => v != null && v !== '')
  const missing = context.missing_sections ?? []
  const identity = (dna.identity ?? {}) as Record<string, string>

  // 按蓝图顺序展示已填写的段落，避免把空段落也铺一遍
  const dnaSections = (Object.keys(SECTION_LABELS) as (keyof Dna)[])
    .filter((k) => k !== 'brand_name' && k !== 'identity' && k !== 'unknowns')
    .map((k) => ({ key: k, label: SECTION_LABELS[k], values: asStrings(dna[k]) }))
    .filter((s) => s.values.length > 0)

  return (
    <Card className="mt-3 bg-ink-950/40 p-4">
      <Section title="品牌">
        <p className="mt-1 text-[13px] text-mist-100">
          {brand.name ?? '未命名'}
          {brand.industry ? <span className="text-fg-muted"> · {brand.industry}</span> : null}
        </p>
        {brand.description ? <p className="mt-1 text-[12.5px] text-mist-300">{brand.description}</p> : null}
        {!brand.description ? <p className="mt-1 text-[12.5px] text-fg-faint">AI 不知道这家店怎么描述自己。</p> : null}
      </Section>

      <Section title="身份信息">
        {Object.keys(identity).length ? (
          <div className="mt-1 space-y-0.5 text-[12.5px] text-mist-200">
            {Object.entries(identity).map(([k, v]) => (
              <p key={k}>
                <span className="text-fg-muted">{identityLabel(k)}：</span>
                {v || '（空）'}
              </p>
            ))}
          </div>
        ) : null}
      </Section>

      {dnaSections.map((s) => (
        <Section key={s.key} title={s.label}>
          <AsList items={s.values} />
        </Section>
      ))}

      <Section title="AI 不知道的部分" empty="没有缺口，所有核心段落已补齐。">
        {missing.length ? (
          <ul className="mt-1 space-y-0.5 text-[12.5px] text-gold-400">
            {missing.map((k) => (
              <li key={String(k)}>· {SECTION_LABELS[k as keyof typeof SECTION_LABELS] ?? identityLabel(String(k))}</li>
            ))}
          </ul>
        ) : null}
      </Section>

      <Section title={`品牌访谈${interview.length ? `（${interview.length} 条）` : ''}`} empty="还没做访谈。">
        {interview.length ? (
          <div className="mt-1 space-y-1.5">
            {interview.slice(0, 6).map((a, i) => (
              <div key={i} className="text-[12.5px]">
                <p className="text-fg-muted">{a.question}</p>
                <p className="text-mist-200">{a.answer}</p>
              </div>
            ))}
          </div>
        ) : null}
      </Section>

      <Section title={`已确认事实${facts.length ? `（${facts.length} 条）` : ''}`} empty="还没有录入事实数据。">
        {facts.length ? (
          <div className="mt-1 space-y-0.5 text-[12.5px] text-mist-200">
            {facts.map(([k, v]) => (
              <p key={k}>
                <span className="text-fg-muted">{k}：</span>
                {String(v)}
              </p>
            ))}
          </div>
        ) : null}
      </Section>

      <RawJson value={context} />
    </Card>
  )
}
