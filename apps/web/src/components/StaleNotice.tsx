/**
 * Stale markers for the UI (ADR-0042 redline 12).
 *
 * Two shapes on purpose:
 * - `StaleBadge` for lists — one glance says "do not ship this yet";
 * - `StaleNotice` for detail pages — says what changed, and makes the operator write
 *   down what they checked before it can be cleared. No "clear all" anywhere.
 */

import { useState } from 'react'
import { Button, Card, cx } from './ui/primitives'
import { useClearStaleMark, type StaleMark } from '../lib/staleness'

export function StaleBadge({ className }: { className?: string }) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1.5 rounded-full border border-gold-400/40 bg-gold-400/15 px-2 py-0.5 text-[11px] font-medium text-gold-400',
        className,
      )}
      title="品牌或平台信息已变更，需要重新核对后才能真正发出"
    >
      <span className="size-1.5 rounded-full bg-current" />
      待核对
    </span>
  )
}

export function StaleNotice({
  marks,
  ws,
  onCleared,
}: {
  marks: StaleMark[]
  ws: string | null
  onCleared?: () => void
}) {
  const clearMark = useClearStaleMark(ws)
  const [draft, setDraft] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (marks.length === 0) return null

  async function submit(markId: string) {
    const basis = (draft[markId] ?? '').trim()
    if (!basis) {
      setError('请写下你核对了什么，这一栏不能空')
      return
    }
    setError(null)
    setBusy(markId)
    try {
      await clearMark(markId, basis)
      onCleared?.()
    } catch (e) {
      setError((e as Error).message || '清除失败')
    } finally {
      setBusy(null)
    }
  }

  return (
    <Card className="border-gold-400/40 bg-gold-400/[0.06] p-4">
      <p className="text-[13px] font-medium text-gold-400">品牌或平台信息已变更，这篇内容需要先核对</p>
      <p className="mt-1 text-[12px] text-mist-300">
        系统不会替你判断它还对不对。核对完写下依据，才可以继续批准或排期。
      </p>
      <div className="mt-3 space-y-3">
        {marks.map((mark) => (
          <div key={mark.id} className="rounded-lg border border-ink-700 bg-ink-900/60 p-3">
            <p className="text-[12.5px] text-mist-200">{mark.event_summary ?? '来源变更'}</p>
            <p className="mt-0.5 text-[11.5px] text-fg-muted">{mark.reason ?? '需要人工确认是否仍然适用'}</p>
            <div className="mt-2 flex flex-col gap-2 sm:flex-row">
              <input
                className="flex-1 rounded border border-ink-700 bg-ink-950/60 px-2 py-1.5 text-[12.5px] text-mist-100 outline-none focus:border-gold-400/50"
                placeholder="你核对了什么？例：脚本只引用版型段，本片不涉及"
                value={draft[mark.id] ?? ''}
                onChange={(e) => setDraft({ ...draft, [mark.id]: e.target.value })}
              />
              <Button size="sm" variant="outline" disabled={busy === mark.id} onClick={() => submit(mark.id)}>
                {busy === mark.id ? '提交中…' : '已核对，解除'}
              </Button>
            </div>
          </div>
        ))}
      </div>
      {error ? <p className="mt-2 text-[11.5px] text-ember-400">{error}</p> : null}
    </Card>
  )
}
