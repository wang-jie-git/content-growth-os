import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Button, Field, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'

type Stage = 'request' | 'confirm'

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [stage, setStage] = useState<Stage>(params.get('token') ? 'confirm' : 'request')
  const [email, setEmail] = useState('')
  const [token, setToken] = useState(params.get('token') ?? '')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (stage === 'confirm' && password !== confirmPassword) {
      setError('两次输入的新密码不一致')
      return
    }
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      if (stage === 'request') {
        const data = await request<{ message: string }>('/api/v1/auth/password-reset/request', {
          method: 'POST',
          body: { email },
        })
        setMessage(data.message)
      } else {
        const data = await request<{ message: string }>('/api/v1/auth/password-reset/confirm', {
          method: 'POST',
          body: { token, new_password: password },
        })
        setMessage(`${data.message}，即将返回登录`)
        window.setTimeout(() => navigate('/login', { replace: true }), 1200)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败')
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
          <p className="mt-5 font-display text-[15px] text-mist-300">找回密码</p>
        </div>

        <form onSubmit={submit} className="space-y-4 rounded-xl border border-ink-800 bg-ink-900/60 p-6">
          <div className="mb-2 flex rounded-md border border-ink-700 p-0.5 text-[13px]">
            <button
              type="button"
              onClick={() => {
                setStage('request')
                setError(null)
                setMessage(null)
              }}
              className={`flex-1 rounded px-3 py-1.5 transition-colors ${
                stage === 'request' ? 'bg-ink-700 text-mist-100' : 'text-fg-muted hover:text-mist-300'
              }`}
            >
              申请重置
            </button>
            <button
              type="button"
              onClick={() => {
                setStage('confirm')
                setError(null)
                setMessage(null)
              }}
              className={`flex-1 rounded px-3 py-1.5 transition-colors ${
                stage === 'confirm' ? 'bg-ink-700 text-mist-100' : 'text-fg-muted hover:text-mist-300'
              }`}
            >
              设置新密码
            </button>
          </div>

          {stage === 'request' ? (
            <>
              <Field label="邮箱" hint="如果该邮箱已注册，系统会发送单次有效的重置链接">
                <input
                  className={inputClass}
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                />
              </Field>
            </>
          ) : (
            <>
              <Field label="重置令牌" hint="从重置邮件链接中自动填入，也可手动粘贴">
                <input
                  className={inputClass}
                  required
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                />
              </Field>
              <Field label="新密码" hint="至少 8 位">
                <input
                  className={inputClass}
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
              <Field label="确认新密码" hint="请再次输入新密码">
                <input
                  className={inputClass}
                  type="password"
                  required
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                />
              </Field>
              {confirmPassword && password !== confirmPassword ? (
                <p className="text-[13px] text-ember-400">两次输入的新密码不一致</p>
              ) : null}
            </>
          )}

          {message ? <p className="text-[13px] text-moss-400">{message}</p> : null}
          {error ? <p className="text-[13px] text-ember-400">{error}</p> : null}

          <Button
            type="submit"
            loading={busy}
            className="w-full"
            disabled={stage === 'confirm' && (password !== confirmPassword || password.length < 8 || !token)}
          >
            {stage === 'request' ? '发送重置链接' : '确认重置'}
          </Button>
        </form>

        <p className="mt-5 text-center text-[12px] text-fg-muted">
          <Link to="/login" className="hover:text-mist-100">
            返回登录
          </Link>
        </p>
      </div>
    </div>
  )
}
