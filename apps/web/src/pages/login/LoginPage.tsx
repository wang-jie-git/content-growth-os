import { useState } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { Button, Field, inputClass } from '../../components/ui/primitives'
import { useAuth } from '../../lib/auth'

export function LoginPage() {
  const { me, login, register, loading } = useAuth()
  const location = useLocation()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (!loading && me) {
    const from = (location.state as { from?: string } | null)?.from ?? '/dashboard'
    return <Navigate to={from} replace />
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mode === 'login') await login(email, password)
      else await register(email, password, displayName)
    } catch (err) {
      setError(err instanceof Error ? err.message : '登录失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grain flex min-h-screen items-center justify-center bg-ink-950 px-6">
      <div className="relative z-10 w-full max-w-sm">
        <div className="mb-10 text-center">
          <p className="font-display text-2xl tracking-[0.4em] text-mist-100">远山如</p>
          <p className="mt-2 text-[11px] tracking-[0.5em] -mr-[0.5em] text-fg-muted">内容增长系统</p>
          <p className="mt-6 font-display text-[15px] leading-relaxed text-mist-300">
            让内容生产成为系统
            <br />
            让增长复盘成为闭环
          </p>
        </div>

        <form onSubmit={submit} className="space-y-4 rounded-xl border border-ink-800 bg-ink-900/60 p-6">
          <div className="mb-2 flex rounded-md border border-ink-700 p-0.5 text-[13px]">
            {(['login', 'register'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setMode(m)}
                className={`flex-1 rounded px-3 py-1.5 transition-colors ${
                  mode === m ? 'bg-ink-700 text-mist-100' : 'text-fg-muted hover:text-mist-300'
                }`}
              >
                {m === 'login' ? '登录' : '注册'}
              </button>
            ))}
          </div>

          {mode === 'register' ? (
            <Field label="称呼">
              <input
                className={inputClass}
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="远山如主理人"
              />
            </Field>
          ) : null}

          <Field label="邮箱">
            <input
              className={inputClass}
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </Field>

          <Field label="密码" hint={mode === 'register' ? '至少 8 位' : undefined}>
            <input
              className={inputClass}
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>

          {error ? <p className="text-[13px] text-ember-400">{error}</p> : null}

          {mode === 'login' ? (
            <p className="text-right text-[12px] text-fg-muted">
              <Link to="/reset-password" className="hover:text-mist-100">
                找回密码？
              </Link>
            </p>
          ) : null}

          <Button type="submit" loading={busy} className="w-full">
            {mode === 'login' ? '进入工作台' : '创建工作区'}
          </Button>
        </form>
      </div>
    </div>
  )
}
