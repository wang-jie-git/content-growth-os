import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, ErrorState, Skeleton, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import type { Interview } from '../../lib/brand-types'

export function InterviewPanel({ ws, brandId, onDone }: { ws: string; brandId: string; onDone: () => void }) {
  const qc = useQueryClient()
  const [drafts, setDrafts] = useState<Record<string, string>>({})

  const interview = useQuery({
    queryKey: ['interview', ws, brandId],
    queryFn: () => request<Interview>(`/api/v1/workspaces/${ws}/brands/${brandId}/interview`),
  })

  const save = useMutation({
    mutationFn: (payload: { question_key: string; answer: string | null }) =>
      request<Interview>(`/api/v1/workspaces/${ws}/brands/${brandId}/interview/answers`, { method: 'POST', body: payload }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['interview', ws, brandId] })
      onDone()
    },
  })

  if (interview.isLoading) return <Skeleton className="h-64" />
  if (interview.isError) return <ErrorState error={interview.error} />

  const data = interview.data!
  const answeredKeys = new Set(data.answers.map((a) => a.key))
  const answerOf = (key: string) => data.answers.find((a) => a.key === key)?.answer ?? ''

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
      <div className="space-y-3">
        {data.questions.map((q, idx) => {
          const answered = answeredKeys.has(q.key)
          const value = drafts[q.key] ?? answerOf(q.key)
          return (
            <Card key={q.key} className="p-4">
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-[13.5px] text-mist-100">
                  <span className="mr-2 font-mono text-[11px] text-fg-muted">{String(idx + 1).padStart(2, '0')}</span>
                  {q.label}
                  {answered ? <span className="ml-2 text-[11.5px] text-moss-400">已答</span> : null}
                </p>
                {answered ? (
                  <button
                    className="text-[11.5px] text-fg-muted hover:text-ember-400"
                    onClick={() => {
                      setDrafts((d) => ({ ...d, [q.key]: '' }))
                      save.mutate({ question_key: q.key, answer: null })
                    }}
                  >
                    跳过 / 清除
                  </button>
                ) : null}
              </div>
              <p className="mt-1 text-[11.5px] text-fg-muted">{q.hint}</p>
              <div className="mt-2 flex gap-2">
                <input
                  className={inputClass}
                  value={value}
                  placeholder="可以直接跳过，AI 会把缺的写进「待确认项」"
                  onChange={(e) => setDrafts((d) => ({ ...d, [q.key]: e.target.value }))}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') save.mutate({ question_key: q.key, answer: value || null })
                  }}
                />
                <Button
                  size="sm"
                  variant="outline"
                  loading={save.isPending && save.variables?.question_key === q.key}
                  onClick={() => save.mutate({ question_key: q.key, answer: value || null })}
                >
                  保存
                </Button>
              </div>
            </Card>
          )
        })}
        {save.isError ? <p className="text-[12.5px] text-ember-400">{(save.error as Error).message}</p> : null}
      </div>

      <Card className="h-fit p-4 text-[12.5px] leading-relaxed text-mist-300">
        <p className="font-display text-[16px] text-mist-100">访谈不需要填完</p>
        <p className="mt-2">
          已回答 {data.answered}/{data.total}。任何一条都可以跳过 —— 跳过会变成 DNA 里的「待确认项」，而不是被编造出来。
        </p>
        <p className="mt-2 text-fg-muted">回答越具体（原话、数字、体型），后面生成的内容越不像模板。</p>
      </Card>
    </div>
  )
}
