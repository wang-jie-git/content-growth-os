import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../lib/auth'
import { Button } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'

export type NavItem = { to: string; label: string; en: string; ready: boolean; phase?: string }

export const NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: '工作台', en: 'Dashboard', ready: true },
  { to: '/brands', label: '品牌中心', en: 'Brand Center', ready: false, phase: 'Phase 2' },
  { to: '/projects', label: '内容项目', en: 'Projects', ready: false, phase: 'Phase 3' },
  { to: '/content', label: '内容创作', en: 'Content Studio', ready: false, phase: 'Phase 5' },
  { to: '/calendar', label: '内容日历', en: 'Calendar', ready: false, phase: 'Phase 7' },
  { to: '/assets', label: '资产中心', en: 'Assets', ready: false, phase: 'Phase 7' },
  { to: '/analytics', label: '增长分析', en: 'Analytics', ready: false, phase: 'Phase 8' },
  { to: '/ai-team', label: 'AI 内容团队', en: 'AI Team', ready: true },
  { to: '/settings', label: '设置', en: 'Settings', ready: true },
]

export function AppShell() {
  const { me, workspace, memberships, logout, selectWorkspace } = useAuth()
  const navigate = useNavigate()

  return (
    <div className="grain flex min-h-screen bg-ink-950">
      <aside className="relative z-10 flex w-64 shrink-0 flex-col border-r border-ink-800 bg-ink-900/40">
        <div className="px-5 pb-6 pt-7">
          <p className="font-display text-[15px] tracking-[0.35em] text-mist-100">远山如</p>
          <p className="mt-1 text-[11px] uppercase tracking-[0.22em] text-ink-500">Content Growth OS</p>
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
                <span className="text-[10px] uppercase tracking-widest text-ink-500">{item.en}</span>
              </NavLink>
            ) : (
              <div
                key={item.to}
                title={`${item.phase} 交付`}
                className="flex cursor-not-allowed items-baseline justify-between rounded-md px-3 py-2 text-[13.5px] text-ink-500"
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
          <div className="flex items-center justify-between text-ink-500">
            <span className="truncate">
              {me?.user.display_name || me?.user.email} · {workspace?.role}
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
        </div>
      </aside>

      <main className="relative z-10 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
