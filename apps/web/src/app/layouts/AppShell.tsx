import { useEffect, useState } from 'react'
import { PanelLeftClose, PanelLeftOpen } from 'lucide-react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../lib/auth'
import { Button } from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import { roleLabel } from '../../lib/labels'
import { ThemeSwitch } from '../../components/ui/ThemeSwitch'
import {
  SIDEBAR_MODE_LABELS,
  SIDEBAR_WIDTH,
  clampSidebarWidth,
  clearSidebarMode,
  isSidebarVisible,
  nextSidebarMode,
  readSidebarWidth,
  writeSidebarWidth,
  type SidebarMode,
} from './app-shell'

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
  { to: '/settings/connectors', label: '外部连接器', ready: true },
  { to: '/settings', label: '设置', ready: true },
]

export function AppShell() {
  const { me, workspace, memberships, logout, selectWorkspace } = useAuth()
  const navigate = useNavigate()
  // 每次加载都从自适应开始：桌面展开、手机/竖屏折叠。
  // 旧版本曾把手动状态写入 localStorage，这里主动清理，避免刷新后仍是折叠。
  const [mode, setMode] = useState<SidebarMode>('auto_hidden')
  const [viewportWidth, setViewportWidth] = useState(() =>
    typeof window === 'undefined' ? 1440 : window.innerWidth,
  )
  const [isPortrait, setIsPortrait] = useState(() =>
    typeof window === 'undefined' ? false : window.matchMedia('(orientation: portrait)').matches,
  )
  const [sidebarWidth, setSidebarWidth] = useState(() =>
    typeof window === 'undefined' ? SIDEBAR_WIDTH.default : readSidebarWidth(window.localStorage),
  )

  useEffect(() => {
    if (typeof window === 'undefined') return
    clearSidebarMode(window.localStorage)
    const onResize = () => {
      const width = window.innerWidth
      setViewportWidth(width)
      setIsPortrait(window.matchMedia('(orientation: portrait)').matches)
      setSidebarWidth((current) => clampSidebarWidth(current, width))
    }
    const media = window.matchMedia('(orientation: portrait)')
    media.addEventListener('change', onResize)
    window.addEventListener('resize', onResize)
    window.addEventListener('orientationchange', onResize)
    return () => {
      media.removeEventListener('change', onResize)
      window.removeEventListener('resize', onResize)
      window.removeEventListener('orientationchange', onResize)
    }
  }, [])

  const visible = isSidebarVisible(mode, viewportWidth, isPortrait)
  const iconClass =
    'inline-flex h-7 w-7 items-center justify-center rounded border border-ink-700 text-fg-muted transition-colors hover:border-ink-600 hover:text-mist-100'
  const toggleSidebar = () => {
    const next = nextSidebarMode(mode, viewportWidth, isPortrait)
    setMode(next)
    // 刷新后恢复自适应：桌面展开、手机/竖屏折叠。
    // 不把手动状态写死，否则在桌面刷新时会保留上一次的“收起”。
    if (typeof window !== 'undefined') clearSidebarMode(window.localStorage)
  }

  const setResizedWidth = (width: number, viewport = viewportWidth) => {
    const next = clampSidebarWidth(width, viewport)
    setSidebarWidth(next)
    if (typeof window !== 'undefined') writeSidebarWidth(window.localStorage, next)
  }

  const startResize = (event: React.PointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    const startX = event.clientX
    const startWidth = sidebarWidth
    let latestWidth = startWidth

    const onMove = (moveEvent: PointerEvent) => {
      latestWidth = clampSidebarWidth(startWidth + moveEvent.clientX - startX, window.innerWidth)
      setSidebarWidth(latestWidth)
    }
    const finish = () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', finish)
      window.removeEventListener('pointercancel', finish)
      document.body.style.removeProperty('cursor')
      document.body.style.removeProperty('user-select')
      writeSidebarWidth(window.localStorage, latestWidth)
    }

    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', finish)
    window.addEventListener('pointercancel', finish)
  }

  const onResizeKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'ArrowLeft') {
      event.preventDefault()
      setResizedWidth(sidebarWidth - 16)
    } else if (event.key === 'ArrowRight') {
      event.preventDefault()
      setResizedWidth(sidebarWidth + 16)
    } else if (event.key === 'Home') {
      event.preventDefault()
      setResizedWidth(SIDEBAR_WIDTH.default)
    } else if (event.key === 'End') {
      event.preventDefault()
      setResizedWidth(SIDEBAR_WIDTH.max)
    }
  }

  return (
    <div className="grain flex h-screen overflow-hidden bg-ink-950">
      {visible ? (
        <aside
          className="relative z-20 flex h-screen shrink-0 flex-col border-r border-ink-800 bg-ink-900/40"
          style={{ width: sidebarWidth }}
        >
          <div
            role="separator"
            aria-label="调节侧边栏宽度"
            aria-orientation="vertical"
            aria-valuemin={SIDEBAR_WIDTH.min}
            aria-valuemax={SIDEBAR_WIDTH.max}
            aria-valuenow={sidebarWidth}
            tabIndex={0}
            title="拖动调节宽度；双击恢复默认"
            className="absolute inset-y-0 -right-1 z-30 w-2 cursor-col-resize outline-none hover:bg-ember-500/40 focus-visible:bg-ember-500/60"
            onPointerDown={startResize}
            onDoubleClick={() => setResizedWidth(SIDEBAR_WIDTH.default)}
            onKeyDown={onResizeKeyDown}
          />
          <div className="flex items-start justify-between px-5 pb-6 pt-7">
            <div>
              <p className="font-display text-[15px] tracking-[0.35em] text-mist-100">远山如</p>
              {/* 原先这里是英文 "Content Growth OS"。中文用「字距」而非「字母距」
                  维持同样的横向节奏，否则中文小字会挤成一团。 */}
              <p className="mt-1 text-[11px] tracking-[0.4em] -mr-[0.4em] text-fg-muted">内容增长系统</p>
            </div>
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label={visible ? '收起侧边栏' : '展开侧边栏'}
              title={`侧边栏：${SIDEBAR_MODE_LABELS[mode]}（点击${visible ? '收起' : '展开'}）`}
              className={iconClass}
            >
              <PanelLeftClose aria-hidden="true" size={15} strokeWidth={1.7} />
            </button>
          </div>

          <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-3">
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

          <div className="shrink-0 space-y-3 border-t border-ink-800 bg-ink-900/70 p-4 text-[12px]">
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
      ) : null}

      {!visible ? (
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label="展开侧边栏"
          title={`侧边栏：${SIDEBAR_MODE_LABELS[mode]}（点击展开）`}
          className={`absolute left-3 top-3 z-30 ${iconClass} bg-ink-900/80 backdrop-blur`}
        >
          <PanelLeftOpen aria-hidden="true" size={15} strokeWidth={1.7} />
        </button>
      ) : null}

      <main className="relative z-10 h-screen min-w-0 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  )
}
