import type { ReactNode } from 'react'
import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'
import { taskStatusLabel } from '../../lib/labels'

export function cx(...parts: (string | undefined | false | null)[]) {
  return twMerge(clsx(parts))
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading,
  className,
  ...rest
}: {
  children: ReactNode
  variant?: 'primary' | 'ghost' | 'outline' | 'danger'
  size?: 'sm' | 'md'
  loading?: boolean
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed'
  const sizes = { sm: 'h-8 px-3 text-[13px]', md: 'h-10 px-4 text-sm' }
  const variants = {
    primary: 'bg-ember-500 text-white hover:bg-ember-400',
    ghost: 'text-mist-300 hover:bg-ink-800 hover:text-mist-100',
    outline: 'border border-ink-600 text-mist-200 hover:border-ink-500 hover:bg-ink-800',
    danger: 'bg-ink-700 text-ember-400 hover:bg-ink-600',
  }
  return (
    <button
      // Default to "button". An HTML button inside a form defaults to type="submit",
      // which silently reloads the page instead of running onClick. The login form is
      // the only place that should submit, and it sets type="submit" explicitly.
      type="button"
      className={cx(base, sizes[size], variants[variant], className)}
      disabled={loading || rest.disabled}
      {...rest}
    >
      {loading ? <span className="size-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" /> : null}
      {children}
    </button>
  )
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('rounded-xl border border-ink-700 bg-ink-900/70', className)}>{children}</div>
}

const STATUS_STYLES: Record<string, string> = {
  succeeded: 'bg-moss-400/15 text-moss-400 border-moss-400/30',
  running: 'bg-gold-400/15 text-gold-400 border-gold-400/30',
  queued: 'bg-ink-600 text-mist-300 border-ink-500',
  failed: 'bg-ember-500/15 text-ember-400 border-ember-500/30',
  cancelled: 'bg-ink-600 text-mist-300 border-ink-500',
}

export function StatusPill({
  status,
  label,
  className,
}: {
  status: string
  label?: string
  className?: string
}) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium tracking-wide',
        STATUS_STYLES[status] ?? 'bg-ink-600 text-mist-300 border-ink-500',
        className,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {/* 默认显示中文状态；原始状态值在 title 里保留，便于排查 */}
      <span title={status}>{label ?? taskStatusLabel(status)}</span>
    </span>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block space-y-1.5">
      <span className="text-[13px] text-mist-300">{label}</span>
      {children}
      {hint ? <span className="block text-[12px] text-fg-muted">{hint}</span> : null}
    </label>
  )
}

export const inputClass =
  'w-full rounded-md border border-ink-600 bg-ink-950/60 px-3 py-2 text-sm text-mist-100 outline-none placeholder:text-fg-muted focus:border-ember-500/60 focus:ring-1 focus:ring-ember-500/30'

export function EmptyState({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-ink-600 px-6 py-12 text-center">
      <p className="font-display text-lg text-mist-100">{title}</p>
      <p className="max-w-md text-[13px] text-mist-300">{body}</p>
      {action}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : '未知错误'
  return (
    <div className="rounded-xl border border-ember-500/30 bg-ember-500/5 p-4 text-[13px] text-ember-400">
      <p className="font-medium">加载失败：{message}</p>
      {onRetry ? (
        <button className="mt-2 underline underline-offset-2" onClick={onRetry}>
          重试
        </button>
      ) : null}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('animate-pulse rounded-md bg-ink-800', className)} />
}

export function formatTime(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
