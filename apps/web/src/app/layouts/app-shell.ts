export type SidebarMode = 'expanded' | 'collapsed' | 'auto_hidden'

const STORAGE_KEY = 'cgos.sidebar.mode'

export function normalizeSidebarMode(value: string | null | undefined): SidebarMode {
  if (value === 'collapsed' || value === 'auto_hidden') return value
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

export function isSidebarVisible(mode: SidebarMode, viewportWidth: number): boolean {
  if (mode === 'collapsed') return false
  if (mode === 'auto_hidden') return viewportWidth >= 1280
  return true
}

export function nextSidebarMode(mode: SidebarMode): SidebarMode {
  if (mode === 'expanded') return 'collapsed'
  if (mode === 'collapsed') return 'auto_hidden'
  return 'expanded'
}

export const SIDEBAR_MODE_LABELS: Record<SidebarMode, string> = {
  expanded: '展开',
  collapsed: '收起',
  auto_hidden: '自适应',
}
