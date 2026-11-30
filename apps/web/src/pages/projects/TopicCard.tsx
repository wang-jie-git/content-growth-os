import { Button, Card, StatusPill } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { FORMAT_LABELS, SCORE_DIMS, SCORE_LABELS, STATUS_LABELS, STATUS_TONE, type Topic } from '../../lib/topic-types'

export function TopicCard({
  topic,
  onEdit,
  onStatus,
  onConvert,
  busy,
}: {
  topic: Topic
  onEdit: () => void
  onStatus: (status: string) => void
  onConvert: () => void
  busy: boolean
}) {
  const dims = topic.scores ?? {}
  const overridden = Object.keys(topic.scores_override ?? {}).length > 0
  const terminal = ['converted', 'rejected', 'archived'].includes(topic.status)

  return (
    <Card className={cx('p-4', topic.duplicate_of_id && 'border-gold-400/30')}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-[15.5px] leading-snug text-mist-100">{topic.title}</p>
          <p className="mt-1 text-[12.5px] text-mist-300">{topic.premise}</p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span
            className={cx(
              'font-mono text-[15px]',
              topic.score_total >= 85 ? 'text-moss-400' : topic.score_total >= 65 ? 'text-mist-100' : 'text-gold-400',
            )}
            title="加权总分（0–100）"
          >
            {topic.score_total}
          </span>
          <StatusPill status={STATUS_TONE[topic.status] ?? 'queued'} label={STATUS_LABELS[topic.status] ?? topic.status} />
        </div>
      </div>

      <p className="mt-2 rounded border border-ink-700 bg-ink-950/40 px-2 py-1.5 text-[12.5px] text-mist-200">
        <span className="text-fg-muted">钩子：</span>
        {topic.hook_idea || '（无）'}
      </p>

      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11.5px]">
        {SCORE_DIMS.map((d) => (
          <span key={d} className="text-fg-muted">
            {SCORE_LABELS[d]} <span className={dims[d] ? 'text-mist-200' : 'text-fg-faint'}>{dims[d] ?? '–'}</span>
          </span>
        ))}
        {overridden ? <span className="text-ember-400">已人工调整</span> : null}
        <span className="text-fg-muted">{FORMAT_LABELS[topic.format] ?? topic.format}</span>
      </div>

      {topic.score_rationale ? <p className="mt-1.5 text-[11.5px] text-fg-muted">评分理由：{topic.score_rationale}</p> : null}

      {topic.duplicate_of_id ? (
        <p className="mt-1.5 text-[11.5px] text-gold-400">
          疑似重复（相似度 {topic.similarity?.toFixed(2)}）—— 保留给你判断，系统不会替你删
        </p>
      ) : null}

      {(topic.key_points?.length ?? 0) > 0 ? (
        <ul className="mt-2 space-y-0.5 text-[12px] text-mist-300">
          {(topic.key_points ?? []).slice(0, 4).map((p, i) => (
            <li key={i}>· {p}</li>
          ))}
        </ul>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={onEdit} disabled={topic.status === 'converted'}>
          调整评分
        </Button>
        {topic.status === 'idea' || topic.status === 'researched' ? (
          <Button size="sm" onClick={() => onStatus('selected')} loading={busy}>
            选中
          </Button>
        ) : null}
        {!terminal ? (
          <Button size="sm" variant="ghost" onClick={() => onStatus('rejected')} disabled={busy}>
            淘汰
          </Button>
        ) : null}
        {topic.status === 'selected' ? (
          <Button size="sm" onClick={onConvert} loading={busy}>
            转为内容
          </Button>
        ) : null}
        {topic.status === 'converted' ? (
          <a href="/contents" className="text-[12px] text-ember-400 hover:underline">
            去内容工作室 →
          </a>
        ) : null}
        {topic.task_id ? (
          <a
            href={`/ai-team/tasks/${topic.task_id}`}
            className="ml-auto text-[11.5px] text-ember-400 hover:underline"
          >
            生成任务追踪 →
          </a>
        ) : null}
      </div>
    </Card>
  )
}
