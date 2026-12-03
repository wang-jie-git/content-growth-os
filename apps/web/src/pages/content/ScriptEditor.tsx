import { Card } from '../../components/ui/primitives'
import type { ContentJson, ScriptSection } from '../../lib/content-types'
import { BEAT_LABELS, beatLabel } from '../../lib/labels'

export function ScriptEditor({
  value,
  readOnly,
  onChange,
}: {
  value: ContentJson
  readOnly: boolean
  onChange: (next: ContentJson) => void
}) {
  const patch = (p: Partial<ContentJson>) => onChange({ ...value, ...p })
  const totalSeconds = value.script_sections.reduce((sum, s) => sum + (Number(s.seconds) || 0), 0)

  const patchSection = (index: number, p: Partial<ScriptSection>) =>
    patch({ script_sections: value.script_sections.map((s, i) => (i === index ? { ...s, ...p } : s)) })

  return (
    <div className="space-y-3">
      <Card className="p-4">
        <Label>标题</Label>
        <input className={input} readOnly={readOnly} value={value.title} onChange={(e) => patch({ title: e.target.value })} />
        <Label className="mt-3">开场钩子（前 3 秒）</Label>
        <input className={input} readOnly={readOnly} value={value.hook} onChange={(e) => patch({ hook: e.target.value })} />
        <div className="mt-3 grid grid-cols-2 gap-3">
          <div>
            <Label>目标时长（秒）</Label>
            <input
              type="number"
              className={input}
              readOnly={readOnly}
              value={value.target_duration_seconds}
              onChange={(e) => patch({ target_duration_seconds: Number(e.target.value) })}
            />
          </div>
          <div>
            <Label>分段合计</Label>
            <p className={totalSeconds === value.target_duration_seconds ? 'text-[13px] text-moss-400' : 'text-[13px] text-gold-400'}>
              {totalSeconds} 秒 {totalSeconds === value.target_duration_seconds ? '✓ 与目标一致' : `（目标 ${value.target_duration_seconds} 秒）`}
            </p>
          </div>
        </div>
      </Card>

      <Card className="p-4">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-[13px] text-mist-100">分段脚本</p>
          {!readOnly ? (
            <button
              className="text-[12px] text-ember-400 hover:underline"
              onClick={() =>
                patch({
                  script_sections: [
                    ...value.script_sections,
                    { beat: '', seconds: 5, voiceover: '', visual: '', on_screen_text: '' },
                  ],
                })
              }
            >
              + 增加一段
            </button>
          ) : null}
        </div>
        <div className="space-y-2">
          {value.script_sections.length === 0 ? (
            <p className="text-[12.5px] text-fg-muted">还没有分段。可以手工加，或点右上「AI 生成脚本」。</p>
          ) : null}
          {value.script_sections.map((s, i) => (
            <div key={i} className="rounded-lg border border-ink-700 p-3">
              <div className="flex items-center gap-2">
                <span className="font-mono text-[11px] text-fg-muted">{String(i + 1).padStart(2, '0')}</span>
                {readOnly ? (
                  <span className="w-28 text-[12.5px] text-mist-200">{beatLabel(s.beat) || '未命名分段'}</span>
                ) : (
                  <select
                    className="w-28 bg-transparent text-[12.5px] text-mist-200 outline-none"
                    value={BEAT_LABELS[s.beat] ? s.beat : ''}
                    onChange={(e) => patchSection(i, { beat: e.target.value })}
                  >
                    <option value="">未命名分段</option>
                    {Object.entries(BEAT_LABELS).map(([key, label]) => (
                      <option key={key} value={key}>{label}</option>
                    ))}
                  </select>
                )}
                <input
                  type="number"
                  className="w-16 rounded border border-ink-700 bg-transparent px-1 text-right text-[12px] text-mist-200 outline-none"
                  readOnly={readOnly}
                  value={s.seconds}
                  onChange={(e) => patchSection(i, { seconds: Number(e.target.value) })}
                />
                <span className="text-[11.5px] text-fg-muted">秒</span>
                {!readOnly ? (
                  <button
                    className="ml-auto text-[11.5px] text-fg-muted hover:text-ember-400"
                    onClick={() => patch({ script_sections: value.script_sections.filter((_, j) => j !== i) })}
                  >
                    删除
                  </button>
                ) : null}
              </div>
              <textarea
                className="mt-2 w-full resize-y rounded border border-ink-700 bg-ink-950/50 px-2 py-1.5 text-[13px] leading-relaxed text-mist-100 outline-none"
                rows={2}
                readOnly={readOnly}
                placeholder="口播原文（直接可念）"
                value={s.voiceover}
                onChange={(e) => patchSection(i, { voiceover: e.target.value })}
              />
              <textarea
                className="mt-1.5 w-full resize-y rounded border border-dashed border-ink-700 bg-transparent px-2 py-1.5 text-[12.5px] leading-relaxed text-mist-300 outline-none"
                rows={2}
                readOnly={readOnly}
                placeholder="画面怎么拍（景别 / 动作 / 道具）"
                value={s.visual}
                onChange={(e) => patchSection(i, { visual: e.target.value })}
              />
              <input
                className="mt-1.5 w-full rounded border border-ink-700 bg-ink-950/40 px-2 py-1 text-[12px] text-mist-200 outline-none"
                readOnly={readOnly}
                placeholder="屏幕文字"
                value={s.on_screen_text}
                onChange={(e) => patchSection(i, { on_screen_text: e.target.value })}
              />
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-3 md:grid-cols-2">
        <Card className="p-4">
          <Label>发布文案</Label>
          <textarea
            className={textarea}
            rows={4}
            readOnly={readOnly}
            value={value.caption}
            onChange={(e) => patch({ caption: e.target.value })}
          />
          <Label className="mt-2">话题标签（逗号分隔）</Label>
          <input
            className={input}
            readOnly={readOnly}
            value={value.hashtags.join(', ')}
            onChange={(e) => patch({ hashtags: e.target.value.split(/[,，]/).map((x) => x.trim()).filter(Boolean) })}
          />
          <Label className="mt-2">行动号召</Label>
          <input className={input} readOnly={readOnly} value={value.cta} onChange={(e) => patch({ cta: e.target.value })} />
        </Card>
        <Card className="p-4">
          <Label>拍摄注意事项 / 合规红线</Label>
          <textarea
            className={textarea}
            rows={4}
            readOnly={readOnly}
            value={value.notes}
            onChange={(e) => patch({ notes: e.target.value })}
          />
          <Label className="mt-2">口播全文（自动拼接，可改）</Label>
          <textarea
            className={textarea}
            rows={5}
            readOnly={readOnly}
            value={value.voiceover}
            onChange={(e) => patch({ voiceover: e.target.value })}
          />
        </Card>
      </div>
    </div>
  )
}

const input =
  'mt-1 w-full rounded border border-ink-600 bg-ink-950/60 px-2.5 py-1.5 text-[13px] text-mist-100 outline-none'
const textarea = `${input} resize-y leading-relaxed`

function Label({ children, className = '' }: { children: React.ReactNode; className?: string }) {
  return <p className={`text-[12px] text-fg-muted ${className}`}>{children}</p>
}
