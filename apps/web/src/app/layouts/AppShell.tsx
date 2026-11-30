import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../lib/auth'
import { Button } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { roleLabel } from '../../lib/labels'
import { ThemeSwitch } from '../../components/ui/ThemeSwitch'

// 只有中文名：侧边栏是每天使用的工具，装饰性的英文对照每一眼都在消耗注意力。
export type NavItem = { to: string; label: string; ready: boolean; phase?: string }

export const NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: '工作台', ready: true },
  { to: '/brands', label: '品牌中心', ready: true },
  { to: '/projects', label: '内容项目', ready: true },
  { to: '/contents', label: '内容创作', ready: true },
  { to: '/calendar', label: '内容日历', ready: true },
  { to: '/assets', label: '资产中心', ready: true },
  { to: '/analytics', label: '增长分析', ready: true },
  { to: '/knowledge', label: '经验库', ready: true },
  { to: '/ai-team', label: 'AI 内容团队', ready: true },
  { to: '/settings', label: '设置', ready: true },
]

export function AppShell() {
  const { me, workspace, memberships, logout, selectWorkspace } = useAuth()
  const navigate = useNavigate()

  return (
    <div className="grain flex min-h-screen bg-ink-950">
      <aside className="relative z-10 flex w-64 shrink-0 flex-col border-r border-ink-800 bg-ink-900/40">
        <div className="px-5 pb-6 pt-7">
          <p className="font-display text-[15px] tracking-[0.35em] text-mist-100">远山如</p>
          {/* 原先这里是英文 "Content Growth OS"。中文用「字距」而非「字母距」
              维持同样的横向节奏，否则中文小字会挤成一团。 */}
          <p className="mt-1 text-[11px] tracking-[0.4em] -mr-[0.4em] text-fg-muted">内容增长系统</p>
        </div>

        <nav className="flex-1 space-y-0.5 px-3">
          {NAV_ITEMS.map((item) =>
            item.ready ? (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  cx(
                    'group flex items-baseline justify-between rounded-md px-3 py-2 text-[13.5px] transition-colors',
                    isActive
                      ? 'bg-ink-800 text-mist-100 shadow-[inset_2px_0_0_var(--color-ember-500)]'
                      : 'text-mist-300 hover:bg-ink-800/60 hover:text-mist-100',
                  )
                }
              >
                <span>{item.label}</span>
              </NavLink>
            ) : (
              <div
                key={item.to}
                title={`${item.phase} 交付`}
                className="flex cursor-not-allowed items-baseline justify-between rounded-md px-3 py-2 text-[13.5px] text-fg-muted"
              >
                <span>{item.label}</span>
                <span className="rounded border border-ink-700 px-1 text-[9.5px] uppercase tracking-wider">
                  {item.phase}
                </span>
              </div>
            ),
          )}
        </nav>

        <div className="space-y-3 border-t border-ink-800 p-4 text-[12px]">
          {memberships.length > 1 ? (
            <select
              className="w-full rounded border border-ink-700 bg-ink-900 px-2 py-1.5 text-mist-200"
              value={workspace?.workspace.id ?? ''}
              onChange={(e) => selectWorkspace(e.target.value)}
            >
              {memberships.map((m) => (
                <option key={m.workspace.id} value={m.workspace.id}>
                  {m.workspace.name}
                </option>
              ))}
            </select>
          ) : (
            <p className="truncate text-mist-200">{workspace?.workspace.name}</p>
          )}
          <div className="flex items-center justify-between text-fg-muted">
            <span className="truncate">
              {me?.user.display_name || me?.user.email} · {roleLabel(workspace?.role)}
            </span>
            <Button
              size="sm"
              variant="ghost"
              className="h-6 px-1.5 text-[11px]"
              onClick={async () => {
                await logout()
                navigate('/login')
              }}
            >
              退出
            </Button>
          </div>
          <ThemeSwitch />
        </div>
      </aside>

      <main className="relative z-10 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
