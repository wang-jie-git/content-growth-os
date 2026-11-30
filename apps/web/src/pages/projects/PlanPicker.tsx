/**
 * 执行计划选择器。
 *
 * 原来把全部历史计划平铺成按钮，实测一次有 16 个，其中 3 个是失败的历史重跑。
 * 结果：刚生成的那个混在里面找不着，也看不出哪些在等你批准。
 *
 * 现在的默认视图只给三类：当前选中的、待你批准的、最近跑完的。
 * 其余的收进「显示全部 N 个」后面——历史还在，但不占用注意力。
 */
import { useState } from 'react'
import { cx, formatTime } from '../../components/ui/primitives'
import { taskStatusLabel } from '../../lib/labels'

type Plan = { id: string; status: string; created_at: string; workflow_key?: string }

const RECENT = 4

/** 计划状态：数据库值是 queued / running / awaiting_approval / succeeded / failed / cancelled */
const PLAN_LABELS: Record<string, string> = {
  queued: '排队中',
  running: '执行中',
  awaiting_approval: '待你批准',
  succeeded: '已完成',
  failed: '失败',
  cancelled: '已取消',
}

export const planStatusLabel = (s: string) => PLAN_LABELS[s] ?? taskStatusLabel(s)

/** 执行计划里的工作流名 */
const WORKFLOW_LABELS: Record<string, string> = {
  write_script: '写脚本',
  plan_topics: '生成选题',
  build_strategy: '生成策略',
  diagnose: '经营诊断',
  produce: '拍摄方案',
  review: '内容审计',
}

export const workflowLabel = (k?: string) => (k ? (WORKFLOW_LABELS[k] ?? k) : '')

export function PlanPicker({
  plans,
  value,
  onChange,
}: {
  plans: Plan[]
  value: string | null
  onChange: (id: string) => void
}) {
  const [expanded, setExpanded] = useState(false)

  const priority: Plan[] = []
  const rest: Plan[] = []
  plans.forEach((p, i) => {
    const wanted = p.id === value || p.status === 'awaiting_approval' || i < RECENT
    ;(wanted ? priority : rest).push(p)
  })
  const shown = expanded ? plans : priority

  return (
    <div className="mt-3">
      <div className="flex flex-wrap items-center gap-2 text-[12px]">
        {shown.map((pl) => {
          const active = pl.id === value
          const waiting = pl.status === 'awaiting_approval'
          return (
            <button
              key={pl.id}
              onClick={() => onChange(pl.id)}
              title={workflowLabel(pl.workflow_key)}
              className={cx(
                'rounded border px-2 py-1 transition-colors',
                active
                  ? 'border-ember-500/50 text-mist-100'
                  : waiting
                    ? 'border-gold-400/40 text-gold-400 hover:border-gold-400/70'
                    : 'border-ink-700 text-fg-muted hover:text-mist-300',
              )}
            >
              {formatTime(pl.created_at)} · {planStatusLabel(pl.status)}
            </button>
          )
        })}
        {rest.length > 0 ? (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="rounded px-2 py-1 text-fg-muted hover:text-mist-300 underline decoration-dotted"
          >
            {expanded ? '收起历史' : `显示全部 ${plans.length} 个`}
          </button>
        ) : null}
      </div>
    </div>
  )
}
