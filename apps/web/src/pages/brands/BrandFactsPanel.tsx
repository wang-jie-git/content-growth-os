import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button, Card, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { useWorkspaceId } from '../../lib/auth'
import type { Brand } from '../../lib/brand-types'
import {
  FACT_FIELDS,
  factDraftFromBrand,
  factDraftToFacts,
  type FactDraft,
} from '../../lib/brand-facts'
import { RawJson } from '../ai-team/OutputSummary'

export function BrandFactsPanel({ brand }: { brand: Brand }) {
  const ws = useWorkspaceId()
  const qc = useQueryClient()
  const initial = () => factDraftFromBrand(brand)
  const [draft, setDraft] = useState<FactDraft>(initial)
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

  const dirty = FACT_FIELDS.some((field) => draft[field.key] !== initial()[field.key])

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
            <Button size="sm" variant="outline" disabled={!dirty || save.isPending} onClick={() => setDraft(initial())}>
              放弃修改
            </Button>
            <Button
              size="sm"
              disabled={!dirty || save.isPending}
              loading={save.isPending}
              onClick={() => {
                setMessage(null)
                save.mutate(factDraftToFacts(draft, 'patch'))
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
        {FACT_FIELDS.map((field) => (
          <Card key={field.key} className="p-4">
            <label className="block">
              <span className="text-[13px] text-mist-200">{field.label}</span>
              <span className="mt-0.5 block text-[11.5px] text-fg-muted">{field.hint}</span>
              {field.multiline ? (
                <textarea
                  className={`${inputClass} mt-2 font-mono text-[12.5px]`}
                  rows={4}
                  value={draft[field.key]}
                  placeholder="每行一条；没有就留空"
                  onChange={(e) => setDraft((d) => ({ ...d, [field.key]: e.target.value }))}
                />
              ) : (
                <input
                  className={`${inputClass} mt-2`}
                  value={draft[field.key]}
                  placeholder="没有就留空"
                  onChange={(e) => setDraft((d) => ({ ...d, [field.key]: e.target.value }))}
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
