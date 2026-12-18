import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button, Card, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { Brand } from '../../lib/brand-types'
import { RawJson } from '../ai-team/OutputSummary'

type FactDraft = {
  true_selling_points: string
  certifications: string
  main_markets: string
  typical_buyers: string
  price_or_moq_note: string
  proof_sources: string
  constraints: string
  notes: string
}

const KEYS: { key: keyof FactDraft; label: string; hint: string; multiline?: boolean }[] = [
  { key: 'true_selling_points', label: '真实卖点', hint: '每行一条，只写已经确认的差异化优势。', multiline: true },
  { key: 'certifications', label: '认证与资质', hint: '每行一条；没有就留空，不能让 AI 补写。', multiline: true },
  { key: 'main_markets', label: '主要市场', hint: '每行一条，例如：中东 / 沙特 / 马来西亚。', multiline: true },
  { key: 'typical_buyers', label: '典型客户画像', hint: '每行一条，例如：进口商 / 经销商 / 零售店主。', multiline: true },
  { key: 'price_or_moq_note', label: '价格 / MOQ 备注', hint: '只填对外可确认的口径；不确定写「待补」。' },
  { key: 'proof_sources', label: '证据来源', hint: '每行一条：官网、证书编号、报价单、客户确认记录等。', multiline: true },
  { key: 'constraints', label: '内容禁区', hint: '每行一条，例如：不承诺销量、不写未认证疗效。', multiline: true },
  { key: 'notes', label: '补充说明', hint: '任何 AI 生成前必须先知道的真实背景。', multiline: true },
]

function asLines(value: unknown): string {
  if (Array.isArray(value)) return value.filter((v) => typeof v === 'string').join('\n')
  if (typeof value === 'string') return value
  return ''
}

function fromDraft(draft: FactDraft): Record<string, unknown> {
  const facts: Record<string, unknown> = {}
  for (const item of KEYS) {
    const value = draft[item.key].trim()
    if (!value) {
      facts[item.key] = null
      continue
    }
    if (item.multiline) {
      const lines = value
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
      if (lines.length) facts[item.key] = lines
    } else {
      facts[item.key] = value
    }
  }
  return facts
}

function initialDraft(brand: Brand): FactDraft {
  const facts = brand.facts ?? {}
  return {
    true_selling_points: asLines(facts.true_selling_points),
    certifications: asLines(facts.certifications),
    main_markets: asLines(facts.main_markets),
    typical_buyers: asLines(facts.typical_buyers),
    price_or_moq_note: typeof facts.price_or_moq_note === 'string' ? facts.price_or_moq_note : '',
    proof_sources: asLines(facts.proof_sources),
    constraints: asLines(facts.constraints),
    notes: typeof facts.notes === 'string' ? facts.notes : '',
  }
}

export function BrandFactsPanel({ brand }: { brand: Brand }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const [draft, setDraft] = useState<FactDraft>(() => initialDraft(brand))
  const [message, setMessage] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: (facts: Record<string, unknown>) =>
      request<Brand>(`/api/v1/workspaces/${ws}/brands/${brand.id}`, { method: 'PATCH', body: { facts } }),
    onSuccess: () => {
      setMessage('品牌事实已保存。AI 生成将读取这些事实；仍不会产生自动审批或自动发布。')
      void qc.invalidateQueries({ queryKey: ['brand', ws, brand.id] })
      void qc.invalidateQueries({ queryKey: ['brands', ws] })
    },
  })

  const dirty = KEYS.some((item) => draft[item.key] !== initialDraft(brand)[item.key])

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-display text-[16px] text-mist-100">品牌事实 · 人工维护</h3>
            <p className="mt-1 max-w-3xl text-[12.5px] leading-relaxed text-mist-300">
              这里只填已经核实过的真实资料。AI 只能基于这些事实起草表达，
              <span className="text-gold-400">不得补造认证、销量、评价、经营年限、价格或客户反馈</span>
              。不确定的内容请留空或写「待补」。
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={!dirty || save.isPending}
              onClick={() => setDraft(initialDraft(brand))}
            >
              放弃修改
            </Button>
            <Button
              size="sm"
              disabled={!dirty || save.isPending}
              loading={save.isPending}
              onClick={() => {
                setMessage(null)
                save.mutate(fromDraft(draft))
              }}
            >
              保存事实
            </Button>
          </div>
        </div>
        {message ? <p className="mt-3 rounded border border-moss-400/30 bg-moss-400/5 p-2 text-[12px] text-moss-400">{message}</p> : null}
        {save.isError ? <p className="mt-3 text-[12px] text-ember-400">保存失败：{(save.error as Error).message}</p> : null}
      </Card>

      <div className="grid gap-3 lg:grid-cols-2">
        {KEYS.map((item) => (
          <Card key={item.key} className="p-4">
            <label className="block">
              <span className="text-[13px] text-mist-200">{item.label}</span>
              <span className="mt-0.5 block text-[11.5px] text-fg-muted">{item.hint}</span>
              {item.multiline ? (
                <textarea
                  className={`${inputClass} mt-2 font-mono text-[12.5px]`}
                  rows={4}
                  value={draft[item.key]}
                  placeholder="每行一条；没有就留空"
                  onChange={(e) => setDraft((d) => ({ ...d, [item.key]: e.target.value }))}
                />
              ) : (
                <input
                  className={`${inputClass} mt-2`}
                  value={draft[item.key]}
                  placeholder="没有就留空"
                  onChange={(e) => setDraft((d) => ({ ...d, [item.key]: e.target.value }))}
                />
              )}
            </label>
          </Card>
        ))}
      </div>

      <Card className="p-4">
        <h3 className="font-display text-[15px] text-mist-100">当前存储结构</h3>
        <p className="mt-1 text-[12px] text-fg-muted">
          保存的是 <code className="font-mono">brand.facts</code> JSONB；固定键便于 AI 读取，清空字段会删除对应键，其他自定义键保留。
        </p>
        <RawJson value={brand.facts ?? {}} />
      </Card>
    </div>
  )
}
