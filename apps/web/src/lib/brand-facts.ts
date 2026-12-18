/** Shared structure for human-maintained brand facts. */

export type FactDraft = {
  true_selling_points: string
  certifications: string
  main_markets: string
  typical_buyers: string
  price_or_moq_note: string
  proof_sources: string
  constraints: string
  notes: string
}

export const FACT_FIELDS: { key: keyof FactDraft; label: string; hint: string; multiline?: boolean }[] = [
  { key: 'true_selling_points', label: '真实卖点', hint: '每行一条，只写已经确认的差异化优势。', multiline: true },
  { key: 'certifications', label: '认证与资质', hint: '每行一条；没有就留空，不能让 AI 补写。', multiline: true },
  { key: 'main_markets', label: '主要市场', hint: '每行一条，例如：中东 / 沙特 / 马来西亚。', multiline: true },
  { key: 'typical_buyers', label: '典型客户画像', hint: '每行一条，例如：进口商 / 经销商 / 零售店主。', multiline: true },
  { key: 'price_or_moq_note', label: '价格 / MOQ 备注', hint: '只填对外可确认的口径；不确定写「待补」。' },
  {
    key: 'proof_sources',
    label: '证据来源',
    hint: '每行一条：证书、报价单、客户确认记录或工作台来源记录；来源记录不等于认证证明。',
    multiline: true,
  },
  { key: 'constraints', label: '内容禁区', hint: '每行一条，例如：不承诺销量、不写未认证疗效。', multiline: true },
  { key: 'notes', label: '补充说明', hint: '任何 AI 生成前必须先知道的真实背景。', multiline: true },
]

export function emptyFactDraft(): FactDraft {
  return {
    true_selling_points: '',
    certifications: '',
    main_markets: '',
    typical_buyers: '',
    price_or_moq_note: '',
    proof_sources: '',
    constraints: '',
    notes: '',
  }
}

export function asFactLines(value: unknown): string {
  if (Array.isArray(value)) return value.filter((v) => typeof v === 'string').join('\n')
  if (typeof value === 'string') return value
  return ''
}

export function factDraftFromBrand(brand: { facts?: Record<string, unknown> }): FactDraft {
  const facts = brand.facts ?? {}
  return {
    true_selling_points: asFactLines(facts.true_selling_points),
    certifications: asFactLines(facts.certifications),
    main_markets: asFactLines(facts.main_markets),
    typical_buyers: asFactLines(facts.typical_buyers),
    price_or_moq_note: typeof facts.price_or_moq_note === 'string' ? facts.price_or_moq_note : '',
    proof_sources: asFactLines(facts.proof_sources),
    constraints: asFactLines(facts.constraints),
    notes: typeof facts.notes === 'string' ? facts.notes : '',
  }
}

/** `patch` writes null for empty fields so the API removes that key; `create` omits empty fields. */
export function factDraftToFacts(draft: FactDraft, mode: 'patch' | 'create' = 'patch'): Record<string, unknown> {
  const facts: Record<string, unknown> = {}
  for (const field of FACT_FIELDS) {
    const value = draft[field.key].trim()
    if (!value) {
      if (mode === 'patch') facts[field.key] = null
      continue
    }
    if (field.multiline) {
      const lines = value
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
      if (lines.length) facts[field.key] = lines
    } else {
      facts[field.key] = value
    }
  }
  return facts
}

type WorkbenchCandidateLike = {
  key: string
  description: string | null
  source_ids: string[]
  strategies: {
    market: string | null
    lang: string | null
    audience: unknown
    message: string | null
    channels: unknown
  }[]
}

function flattenLines(value: unknown): string[] {
  if (Array.isArray(value)) return value.flatMap(flattenLines)
  if (typeof value === 'string') {
    return value
      .split(/[;\n]/)
      .map((line) => line.trim())
      .filter(Boolean)
  }
  if (value && typeof value === 'object') return Object.values(value).flatMap(flattenLines)
  return []
}

function unique(lines: string[]): string[] {
  return [...new Set(lines.filter(Boolean))]
}

function displayChannels(value: unknown): string {
  const lines = flattenLines(value)
  return lines.length ? lines.join(' / ') : ''
}

/** Map only source fields that actually exist; never invent selling points or certifications. */
export function factDraftFromWorkbench(candidate: WorkbenchCandidateLike): FactDraft {
  const markets = unique(candidate.strategies.map((s) => s.market?.trim()).filter((v): v is string => Boolean(v)))
  const buyers = unique(candidate.strategies.flatMap((s) => flattenLines(s.audience)))
  const sources = unique(candidate.source_ids.map((id) => `工作台记录：${id}`))
  const notes: string[] = []
  if (candidate.description?.trim()) notes.push(`工作台描述：${candidate.description.trim()}`)
  for (const strategy of candidate.strategies) {
    const parts: string[] = []
    if (strategy.lang?.trim()) parts.push(`语言 ${strategy.lang.trim()}`)
    const channels = displayChannels(strategy.channels)
    if (channels) parts.push(`渠道 ${channels}`)
    if (strategy.message?.trim()) parts.push(`策略信息 ${strategy.message.trim()}`)
    if (parts.length) notes.push(parts.join('；'))
  }
  notes.push('来源：智能外贸工作台。以上为工作台原始字段，需人工核实后才能作为品牌事实使用。')

  return {
    true_selling_points: '',
    certifications: '',
    main_markets: markets.join('\n'),
    typical_buyers: buyers.join('\n'),
    price_or_moq_note: '',
    proof_sources: sources.join('\n'),
    constraints: '',
    notes: notes.join('\n'),
  }
}
