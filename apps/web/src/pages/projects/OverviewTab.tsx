import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Card, formatTime } from '../../components/ui/primitives'
import { BUYER_TYPE_LABELS, MARKET_LABELS, OBJECTIVE_LABELS, PLATFORM_LABELS, type ProjectDetail } from '../../lib/project-types'

export function OverviewTab({
  detail,
  onStartPlan,
  starting,
  startError,
}: {
  detail: ProjectDetail
  onStartPlan: (instruction: string) => void
  starting: boolean
  startError: unknown
}) {
  const [instruction, setInstruction] = useState('')
  const p = detail.project
  const current = detail.current_strategy
  const ready = Boolean(detail.brand_dna_version)

  return (
    <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
      <div className="space-y-4">
        <Card className="p-5">
          <h2 className="font-display text-[17px] text-mist-100">项目设定</h2>
          <dl className="mt-3 grid grid-cols-2 gap-3 text-[13px] md:grid-cols-3">
            <Row label="目标" value={OBJECTIVE_LABELS[p.objective] ?? p.objective} />
            <Row label="主平台" value={PLATFORM_LABELS[p.primary_platform] ?? p.primary_platform} />
            <Row label="市场" value={MARKET_LABELS[p.market ?? ''] ?? p.market ?? '未设置'} />
            <Row label="内容语言" value={p.locale ?? '默认简体中文'} />
            <Row label="目标买家" value={BUYER_TYPE_LABELS[p.buyer_type ?? ''] ?? p.buyer_type ?? '未设置'} />
            <Row label="创建时间" value={formatTime(p.created_at)} />
            <Row label="品牌基因" value={detail.brand_dna_version ? `正式版 v${detail.brand_dna_version}` : '尚未批准'} />
          </dl>
          <div className="mt-4">
            <p className="text-[12px] text-fg-muted">成功指标</p>
            {p.success_metrics.length ? (
              <ul className="mt-1 space-y-1 text-[13px] text-mist-200">
                {p.success_metrics.map((m) => (
                  <li key={m}>· {m}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-[13px] text-gold-400">未设定 —— 策略会因此无法批准（除非填写理由强制通过）</p>
            )}
          </div>
          {p.description ? <p className="mt-4 text-[13px] leading-relaxed text-mist-300">{p.description}</p> : null}
        </Card>

        <Card className="p-5">
          <h2 className="font-display text-[17px] text-mist-100">当前正式策略</h2>
          {current ? (
            <div className="mt-2 space-y-2 text-[13px]">
              <p className="text-moss-400">
                v{current.version} · 批准于 {formatTime(current.approved_at)}
              </p>
              <p className="text-mist-200">{current.strategy_json.goal}</p>
              <p className="text-fg-muted">支柱：{current.strategy_json.pillars.map((x) => x.name).join(' / ')}</p>
            </div>
          ) : (
            <p className="mt-2 text-[13px] text-fg-muted">还没有已批准的策略。</p>
          )}
        </Card>
      </div>

      <div className="space-y-4">
        <Card className="p-5">
          <h2 className="font-display text-[17px] text-mist-100">下一步</h2>
          <ol className="mt-3 space-y-2 text-[13px]">
            <Step done={ready} label="品牌基因已批准" />
            <Step done={Boolean(detail.strategies_count)} label="有策略草稿" />
            <Step done={Boolean(current)} label="策略已批准" />
            <Step done={detail.pillars_count > 0} label="内容支柱已生成" />
          </ol>
          {ready && !current ? (
            <div className="mt-4 space-y-2">
              <textarea
                className="w-full rounded border border-ink-600 bg-ink-950/60 px-3 py-2 text-[13px] text-mist-100 outline-none placeholder:text-fg-muted"
                rows={2}
                placeholder="这次想重点解决什么？（可选）"
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
              />
              <Button className="w-full" onClick={() => onStartPlan(instruction)} loading={starting}>
                建立策略执行计划
              </Button>
              <p className="text-[11.5px] text-fg-muted">计划需要你批准后才会执行，每一步都可追踪。</p>
              {startError ? <p className="text-[12px] text-ember-400">{(startError as Error).message}</p> : null}
            </div>
          ) : null}
          {!ready ? (
            <p className="mt-3 text-[12.5px] text-gold-400">
              先去 <Link to={`/brands/${p.brand_id}`} className="underline">品牌中心</Link> 生成并批准品牌基因。没有正式品牌基因的策略只是文案，不是策略。
            </p>
          ) : null}
        </Card>
      </div>
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[12px] text-fg-muted">{label}</dt>
      <dd className="mt-0.5 text-mist-200">{value}</dd>
    </div>
  )
}

function Step({ done, label }: { done: boolean; label: string }) {
  return (
    <li className={done ? 'text-moss-400' : 'text-fg-muted'}>
      {done ? '●' : '○'} {label}
    </li>
  )
}
