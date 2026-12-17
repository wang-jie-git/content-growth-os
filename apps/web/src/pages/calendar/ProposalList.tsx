/**
 * Calendar proposals: what the planner suggested, and the right to decline any of it.
 *
 * Nothing here saves itself. Each item needs a tick and a click, there is no "apply all",
 * and conflicts plus missing information are shown above the list — an operator who cannot
 * see why a plan is shaky cannot judge it.
 */

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Card } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'

type ProposalItem = {
  index: number
  scheduled_date: string | null
  content_type: string
  theme: string
  pillar_key: string | null
  production_notes: string | null
  already_applied: boolean
}

type Proposal = {
  task_id: string
  created_at: string | null
  cadence: string | null
  conflicts: string[]
  missing_information: string[]
  items: ProposalItem[]
}

export function useCalendarProposals(ws: string, enabled: boolean) {
  return useQuery({
    queryKey: ['calendar-proposals', ws],
    enabled: Boolean(ws) && enabled,
    queryFn: () => request<Proposal[]>(`/api/v1/workspaces/${ws}/calendar/proposals`),
  })
}

export function ProposalList({ ws, projectId }: { ws: string; projectId: string }) {
  const qc = useQueryClient()
  const proposals = useCalendarProposals(ws, Boolean(projectId))
  const [ticked, setTicked] = useState<Record<string, number[]>>({})
  const [note, setNote] = useState<string | null>(null)

  const apply = useMutation({
    mutationFn: (body: { task_id: string; indexes: number[] }) =>
      request<{ created: { title: string }[] }>(`/api/v1/workspaces/${ws}/calendar/proposals/${body.task_id}/apply`, {
        method: 'POST',
        body: { project_id: projectId, indexes: body.indexes },
      }),
    onSuccess: (r) => {
      setNote(`已加入日历 ${r.created.length} 条：${r.created.map((c) => c.title).join('、')}`)
      void qc.invalidateQueries({ queryKey: ['calendar-proposals', ws] })
      void qc.invalidateQueries({ queryKey: ['calendar', ws] })
    },
    onError: (e: Error) => setNote(e.message),
  })

  if (!projectId) return null
  if (proposals.isLoading) return <Card className="p-4 text-[13px] text-fg-muted">读取排期提案…</Card>
  if (proposals.isError) return <Card className="p-4 text-[13px] text-ember-400">读取失败：{(proposals.error as Error).message}</Card>
  const rows = proposals.data ?? []
  if (rows.length === 0) return null

  return (
    <Card className="p-4">
      <p className="text-[13px] font-medium text-mist-200">排期提案</p>
      <p className="mt-1 text-[11.5px] text-fg-muted">
        提案不是承诺。勾选你认可的条目才会创建草稿并写入日历，未勾选的保持原样。
      </p>

      {rows.map((proposal) => {
        const picked = ticked[proposal.task_id] ?? []
        return (
          <div key={proposal.task_id} className="mt-3 rounded-lg border border-ink-700 p-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-[12.5px] text-mist-200">
                节奏：{proposal.cadence ?? '未给出'}
                {proposal.created_at ? ` · ${proposal.created_at.slice(0, 10)}` : ''}
              </p>
            </div>

            {proposal.conflicts.length > 0 ? (
              <p className="mt-1 text-[11.5px] text-ember-400">冲突：{proposal.conflicts.join('；')}</p>
            ) : null}
            {proposal.missing_information.length > 0 ? (
              <p className="mt-1 text-[11.5px] text-gold-400">
                缺失信息（规划时没这些数据）：{proposal.missing_information.join('；')}
              </p>
            ) : null}

            <div className="mt-2 space-y-1">
              {proposal.items.map((item) => (
                <label
                  key={item.index}
                  className={`flex cursor-pointer items-start gap-2 rounded border border-transparent px-1 py-1 text-[12.5px] ${
                    item.already_applied ? 'opacity-50' : 'hover:border-ink-700'
                  }`}
                >
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    disabled={item.already_applied || apply.isPending}
                    checked={item.already_applied || picked.includes(item.index)}
                    onChange={(e) =>
                      setTicked({
                        ...ticked,
                        [proposal.task_id]: e.target.checked
                          ? [...picked, item.index]
                          : picked.filter((i) => i !== item.index),
                      })
                    }
                  />
                  <span className="text-mist-200">
                    <span className="text-fg-muted">{item.scheduled_date ?? '未给日期'}</span>{' '}
                    {item.theme}
                    <span className="text-fg-faint">
                      {' '}
                      · {item.content_type}
                      {item.pillar_key ? ` · ${item.pillar_key}` : ''}
                      {item.production_notes ? ` · ${item.production_notes}` : ''}
                    </span>
                    {item.already_applied ? <span className="text-fg-faint"> （已加入）</span> : null}
                  </span>
                </label>
              ))}
            </div>

            <Button
              size="sm"
              className="mt-2"
              disabled={picked.length === 0 || apply.isPending}
              onClick={() => apply.mutate({ task_id: proposal.task_id, indexes: picked })}
            >
              {apply.isPending ? '写入中…' : `把选中的 ${picked.length} 条加入日历`}
            </Button>
          </div>
        )
      })}

      {note ? <p className="mt-2 text-[12px] text-fg-muted">{note}</p> : null}
    </Card>
  )
}
