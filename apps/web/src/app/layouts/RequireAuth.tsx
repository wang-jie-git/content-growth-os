import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../lib/auth'

export function RequireAuth({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-950">
        <p className="font-display text-sm tracking-[0.3em] text-fg-muted">LOADING</p>
      </div>
    )
  }
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (me.memberships.length === 0) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-950 px-6 text-center">
        <p className="text-[14px] text-mist-300">当前账号还没有加入任何工作区。</p>
      </div>
    )
  }
  return <>{children}</>
}
