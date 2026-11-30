/**
 * 把 AI 任务的原始输出换成「人话」。
 *
 * 原本这一页用 JSON.stringify 直接摊开整个对象。对开发者有用，对运营者是噪音：
 * 打开这一页是为了「这次 AI 干了什么、结果能不能用」，不是为了读字段名。
 * 原始 JSON 保留在下方一个可折叠区域，需要排查时仍在。
 */
import type { ReactNode } from 'react'
import { beatLabel } from '../../lib/labels'

type Any = Record<string, unknown>

const s = (v: unknown) => (typeof v === 'string' ? v : v == null ? '' : String(v))
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : [])
const obj = (v: unknown): Any => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Any) : {})

function Bullets({ items, mono }: { items: string[]; mono?: boolean }) {
  return (
    <ul className="mt-2 space-y-1 text-[12.5px] text-mist-200">
      {items.map((x, i) => (
        <li key={i} className="flex gap-2">
          <span className="text-fg-muted">·</span>
          <span className={mono ? 'font-mono text-[11.5px]' : undefined}>{x}</span>
        </li>
      ))}
    </ul>
  )
}

function Row({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="flex gap-3 py-1">
      <span className="w-24 shrink-0 text-[12px] text-fg-muted">{k}</span>
      <span className="text-[12.5px] text-mist-200">{v}</span>
    </div>
  )
}

export function OutputSummary({ artifactType, output }: { artifactType: string | null; output: Any }) {
  const o = obj(output)
  const missing = arr(o.missing_information).map(s).filter(Boolean)

  switch (artifactType) {
    case 'topic_batch': {
      const topics = arr(o.topics).map(obj)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            生成了 <b className="text-ember-400">{topics.length}</b> 条选题
          </p>
          {s(o.summary) ? <p className="mt-1.5 text-[12.5px] leading-relaxed text-mist-300">{s(o.summary)}</p> : null}
          <Bullets
            items={topics.map((t) => {
              const scores = obj(t.scores)
              const total = Object.values(scores).reduce<number>((a, b) => a + (Number(b) || 0), 0)
              return `${s(t.title)}（${total} 分）`
            })}
          />
        </div>
      )
    }

    case 'content_script_draft': {
      // 字段名以 ScriptDraft schema 为准：beat / seconds / voiceover / visual。
      // 之前读的是 beat / duration / text，全部不存在，于是每段都渲染成 "hook ()："。
      const sections = arr(o.script_sections).map(obj)
      const total = sections.reduce((a, x) => a + (Number(s(x.seconds)) || 0), 0)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            {s(o.title) || '未命名脚本'} · 共 <b className="text-ember-400">{sections.length}</b> 段
            {total ? <span className="text-fg-muted"> · {total} 秒</span> : null}
          </p>
          <Row k="开场钩子" v={s(o.hook) || '（空）'} />
          <div className="mt-2 space-y-2">
            {sections.map((x, i) => (
              <div key={i} className="rounded border border-ink-800 p-2">
                <p className="text-[12px] text-fg-muted">
                  {String(i + 1).padStart(2, '0')} {beatLabel(s(x.beat))} · {s(x.seconds)} 秒
                </p>
                <p className="mt-0.5 text-[12.5px] text-mist-200">{s(x.voiceover) || '（无口播）'}</p>
                {s(x.visual) ? <p className="mt-0.5 text-[11.5px] text-fg-muted">画面：{s(x.visual).slice(0, 60)}</p> : null}
              </div>
            ))}
          </div>
        </div>
      )
    }

    case 'brand_profile_draft':
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            Brand DNA 草稿：{s(o.brand_name) || '未命名品牌'}
          </p>
          <Row k="定位" v={s(o.positioning) || '（缺失）'} />
          <Row k="目标受众" v={s(o.audience) || '（缺失）'} />
          <Row k="价值主张" v={s(o.value_proposition) || '（缺失）'} />
          {missing.length ? <Row k="待补" v={missing.join('、')} /> : null}
        </div>
      )

    case 'project_strategy_draft': {
      const pillars = arr(o.pillars).map(obj)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            策略草稿：{pillars.length} 个内容支柱
          </p>
          <Row k="目标" v={s(o.goal) || '（空）'} />
          <Bullets items={pillars.map((p) => `${s(p.name)}：${s(p.description).slice(0, 40)}`)} />
        </div>
      )
    }

    case 'diagnosis':
    case 'growth_review': {
      const facts = arr(o.facts).map(obj)
      const issues = arr(o.issues).map(obj)
      const sufficiency = obj(o.data_sufficiency)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            {issues.length} 个问题 · {facts.length} 条事实 · 置信度 {s(o.confidence) || '未给出'}
          </p>
          <Row k="数据充分性" v={s(sufficiency.level) || '未判定'} />
          <Bullets items={issues.map((x) => s(x.title) || s(x.statement) || s(x.description)).filter(Boolean)} />
        </div>
      )
    }

    case 'research_brief': {
      const findings = arr(o.findings).map(obj)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            {o.research_available ? '完成检索' : '未检索'} · {findings.length} 条发现
          </p>
          <Bullets items={findings.map((f) => s(f.claim) || s(f.statement) || s(f.title)).filter(Boolean)} />
        </div>
      )
    }

    case 'production_plan': {
      const shots = arr(o.shot_list).map(obj)
      return (
        <div>
          <p className="text-[13px] text-mist-100">
            拍摄方案：{shots.length} 个镜头，预计 {s(o.estimated_duration)} 秒
          </p>
          <Bullets items={shots.map((x, i) => `镜头 ${i + 1}（${s(x.duration)}s）${s(x.shot)}`)} />
        </div>
      )
    }

    case 'knowledge_proposals': {
      const items = arr(o.items ?? o.proposals).map(obj)
      return (
        <div>
          <p className="text-[13px] text-mist-100">提出 {items.length} 条经验，需你批准后才会生效</p>
          <Bullets items={items.map((x) => s(x.title) || s(x.content).slice(0, 40))} />
        </div>
      )
    }

    default:
      return (
        <div>
          <p className="text-[13px] text-mist-100">输出已生成（{Object.keys(o).length} 个字段）</p>
          <p className="mt-1 text-[12px] text-fg-muted">这类任务暂无摘要视图，可在下方查看原始数据。</p>
        </div>
      )
  }
}

export function RawJson({ value }: { value: unknown }) {
  return (
    <details className="mt-3">
      <summary className="cursor-pointer text-[11.5px] text-fg-muted hover:text-mist-300">
        查看原始数据（技术排查用）
      </summary>
      <pre className="mt-2 max-h-72 overflow-auto rounded-lg border border-ink-800 bg-ink-950/60 p-3 font-mono text-[11px] leading-relaxed text-fg-muted">
        {JSON.stringify(value, null, 2)}
      </pre>
    </details>
  )
}
