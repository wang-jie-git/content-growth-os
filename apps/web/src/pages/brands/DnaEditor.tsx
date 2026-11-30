import { useState } from 'react'
import { Card } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { SECTION_LABELS, identityLabel, type Dna } from '../../lib/brand-types'

type Kind = 'str' | 'list' | 'dict'
type Spec = { key: keyof Dna; kind: Kind }

const FIELDS: Spec[] = [
  { key: 'brand_name', kind: 'str' },
  { key: 'positioning', kind: 'str' },
  { key: 'audience', kind: 'str' },
  { key: 'value_proposition', kind: 'str' },
  { key: 'brand_voice', kind: 'list' },
  { key: 'pain_points', kind: 'list' },
  { key: 'products_services', kind: 'list' },
  { key: 'content_style', kind: 'list' },
  { key: 'proof_points', kind: 'list' },
  { key: 'constraints', kind: 'list' },
  { key: 'goals', kind: 'list' },
  { key: 'platform_preferences', kind: 'list' },
  { key: 'identity', kind: 'dict' },
  { key: 'unknowns', kind: 'list' },
]

const HINTS: Partial<Record<keyof Dna, string>> = {
  positioning: '一句话：什么赛道、为谁、凭什么',
  audience: '谁在为你付钱，他们处在一个什么处境',
  value_proposition: '顾客视角的核心好处，不是自我介绍',
  brand_voice: '可执行的说话方式，比如「用短句」而不是「专业」',
  proof_points: '真实可查的凭据；没有就留空，AI 不会替你补',
}

export function DnaEditor({ dna, readOnly, onChange }: { dna: Dna; readOnly: boolean; onChange: (next: Dna) => void }) {
  return (
    <div className="space-y-4">
      {FIELDS.map((f) => (
        <Card key={f.key} className="p-4">
          <div className="mb-2">
            {/* 右侧原本还显示 identity / platform_preferences 这类数据库键名。
                对使用者没有信息量；排查时看接口返回即可。 */}
            <label className="text-[13px] text-mist-100">{SECTION_LABELS[f.key as keyof typeof SECTION_LABELS]}</label>
          </div>
          {HINTS[f.key] ? <p className="mb-2 text-[11.5px] text-fg-muted">{HINTS[f.key]}</p> : null}
          {f.kind === 'str' ? (
            <textarea
              readOnly={readOnly}
              rows={f.key === 'brand_name' ? 1 : 2}
              className={cx(
                'w-full resize-y rounded border border-ink-600 bg-ink-950/60 px-2.5 py-2 text-[13px] leading-relaxed text-mist-100 outline-none',
                readOnly && 'opacity-70',
              )}
              value={dna[f.key] as string}
              onChange={(e) => onChange({ ...dna, [f.key]: e.target.value })}
            />
          ) : f.kind === 'list' ? (
            <ListEditor
              values={(dna[f.key] ?? []) as string[]}
              readOnly={readOnly}
              onChange={(values) => onChange({ ...dna, [f.key]: values })}
            />
          ) : (
            <DictEditor
              values={dna.identity ?? {}}
              readOnly={readOnly}
              onChange={(values) => onChange({ ...dna, identity: values })}
            />
          )}
        </Card>
      ))}
      {readOnly ? <p className="text-[12px] text-fg-muted">已批准的版本是只读快照。要修改，请「恢复为新版本」或生成新草稿。</p> : null}
    </div>
  )
}

function ListEditor({ values, readOnly, onChange }: { values: string[]; readOnly: boolean; onChange: (v: string[]) => void }) {
  const [adding, setAdding] = useState('')
  // A section absent from the profile (older version, partial AI output) must render as
  // an empty list. It used to throw and white-screen the whole brand page.
  const list = Array.isArray(values) ? values : []
  return (
    <div className="space-y-1.5">
      {list.length === 0 ? <p className="text-[12px] text-fg-muted">（空）——留空是诚实的空，不是失败</p> : null}
      {list.map((v, i) => (
        <div key={i} className="flex items-center gap-2">
          <span className="text-fg-faint">·</span>
          <input
            readOnly={readOnly}
            className="flex-1 rounded border border-transparent bg-transparent px-2 py-1 text-[13px] text-mist-100 outline-none hover:border-ink-700 focus:border-ink-600 focus:bg-ink-950/60"
            value={v}
            onChange={(e) => onChange(values.map((x, j) => (j === i ? e.target.value : x)))}
          />
          {!readOnly ? (
            <button className="text-[11px] text-fg-muted hover:text-ember-400" onClick={() => onChange(values.filter((_, j) => j !== i))}>
              删除
            </button>
          ) : null}
        </div>
      ))}
      {!readOnly ? (
        <div className="flex gap-2 pt-1">
          <input
            className="flex-1 rounded border border-dashed border-ink-600 bg-transparent px-2 py-1 text-[12.5px] text-mist-100 outline-none placeholder:text-fg-muted"
            placeholder="新增一条，回车添加"
            value={adding}
            onChange={(e) => setAdding(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && adding.trim()) {
                onChange([...values, adding.trim()])
                setAdding('')
              }
            }}
          />
        </div>
      ) : null}
    </div>
  )
}

function DictEditor({ values, readOnly, onChange }: { values: Record<string, string>; readOnly: boolean; onChange: (v: Record<string, string>) => void }) {
  const entries = Object.entries(values && typeof values === 'object' ? values : {})
  return (
    <div className="space-y-1.5">
      {entries.length === 0 ? <p className="text-[12px] text-fg-muted">（空）</p> : null}
      {entries.map(([k, v]) => (
        <div key={k} className="flex items-center gap-2 text-[12.5px]">
          <span className="w-24 shrink-0 text-fg-muted" title={k}>
            {identityLabel(k)}
          </span>
          <input
            readOnly={readOnly}
            className="flex-1 rounded border border-transparent bg-transparent px-2 py-1 text-mist-100 outline-none hover:border-ink-700 focus:border-ink-600"
            value={v}
            onChange={(e) => onChange({ ...values, [k]: e.target.value })}
          />
        </div>
      ))}
    </div>
  )
}
