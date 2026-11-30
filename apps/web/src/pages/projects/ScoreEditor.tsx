import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { SCORE_DIMS, SCORE_LABELS, type Topic } from '../../lib/topic-types'

export function ScoreEditor({
  ws,
  topic,
  onClose,
  onSaved,
}: {
  ws: string
  topic: Topic
  onClose: () => void
  onSaved: () => void
}) {
  const [override, setOverride] = useState<Record<string, number>>({ ...(topic.scores_override as Record<string, number>) })
  const [title, setTitle] = useState(topic.title)
  const [hook, setHook] = useState(topic.hook_idea)

  const save = useMutation({
    mutationFn: () =>
      request<Topic>(`/api/v1/workspaces/${ws}/topics/${topic.id}`, {
        method: 'PATCH',
        body: { title, hook_idea: hook, scores_override: Object.keys(override).length ? override : {} },
      }),
    onSuccess: onSaved,
  })

  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-ink-950/70 p-6" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="w-full max-w-xl">
        <Card className="p-5">
          <h3 className="font-display text-[17px] text-mist-100">调整选题</h3>
          <p className="mt-1 text-[12px] text-fg-muted">
            AI 的评分会保留；你在这里改的维度会覆盖它，并重新计算总分。改完的分数会显示「已人工调整」。
          </p>

          <label className="mt-4 block text-[12px] text-fg-muted">标题</label>
          <input
            className="mt-1 w-full rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[13px] text-mist-100 outline-none"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />

          <label className="mt-3 block text-[12px] text-fg-muted">钩子</label>
          <input
            className="mt-1 w-full rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[13px] text-mist-100 outline-none"
            value={hook}
            onChange={(e) => setHook(e.target.value)}
          />

          <div className="mt-4 space-y-2">
            {SCORE_DIMS.map((d) => {
              const aiValue = (topic.scores as Record<string, number>)[d] ?? 0
              const value = override[d] ?? aiValue
              return (
                <div key={d} className="flex items-center gap-3">
                  <span className="w-20 text-[12.5px] text-mist-200">{SCORE_LABELS[d]}</span>
                  <input
                    type="range"
                    min={0}
                    max={5}
                    step={1}
                    value={value}
                    onChange={(e) => setOverride({ ...override, [d]: Number(e.target.value) })}
                    className="flex-1 accent-ember-500"
                  />
                  <span className="w-16 text-right font-mono text-[12.5px] text-mist-100">
                    {value}/5 {override[d] !== undefined ? <span className="text-ember-400">*</span> : null}
                  </span>
                </div>
              )
            })}
          </div>

          {save.isError ? <p className="mt-3 text-[12px] text-ember-400">{(save.error as Error).message}</p> : null}

          <div className="mt-4 flex items-center gap-2">
            <Button size="sm" onClick={() => save.mutate()} loading={save.isPending}>
              保存
            </Button>
            <Button size="sm" variant="ghost" onClick={onClose}>
              取消
            </Button>
            {Object.keys(override).length > 0 ? (
              <button className="ml-auto text-[11.5px] text-fg-muted hover:text-mist-300" onClick={() => setOverride({})}>
                恢复 AI 评分
              </button>
            ) : null}
          </div>
        </Card>
      </div>
    </div>
  )
}
