export type SidebarMode = 'expanded' | 'collapsed' | 'auto_hidden'

const STORAGE_KEY = 'cgos.sidebar.mode'

export function normalizeSidebarMode(value: string | null | undefined): SidebarMode {
  if (value === 'collapsed' || value === 'expanded' || value === 'auto_hidden') return value
  return 'auto_hidden'
}

export function readSidebarMode(storage: Pick<Storage, 'getItem'> | undefined): SidebarMode {
  if (!storage) return 'auto_hidden'
  try {
    return normalizeSidebarMode(storage.getItem(STORAGE_KEY))
  } catch {
    return 'auto_hidden'
  }
}

export function writeSidebarMode(storage: Pick<Storage, 'setItem'> | undefined, mode: SidebarMode): void {
  if (!storage) return
  try {
    storage.setItem(STORAGE_KEY, mode)
  } catch {
    // Storage can be disabled; the current session still works.
  }
}

/**
 * 手机宽度，或竖屏下的窄屏，都视为“移动形态”，此时默认侧边栏自动折叠。
 * 桌面横屏（含常见 1024/1280 宽度）保持展开。
 */
export function isCompactViewport(viewportWidth: number, isPortrait = false): boolean {
  return viewportWidth < 768 || (isPortrait && viewportWidth < 1024)
}

export function isSidebarVisible(
  mode: SidebarMode,
  viewportWidth: number,
  isPortrait = false,
): boolean {
  if (mode === 'collapsed') return false
  if (mode === 'expanded') return true
  return !isCompactViewport(viewportWidth, isPortrait)
}

/**
 * 图标按钮只做用户直觉中的“收起 / 展开”：
 * 当前可见就显式收起，当前不可见就显式展开。
 */
export function nextSidebarMode(
  mode: SidebarMode,
  viewportWidth: number,
  isPortrait = false,
): SidebarMode {
  return isSidebarVisible(mode, viewportWidth, isPortrait) ? 'collapsed' : 'expanded'
}

export const SIDEBAR_MODE_LABELS: Record<SidebarMode, string> = {
  expanded: '展开',
  collapsed: '收起',
  auto_hidden: '自适应',
}
