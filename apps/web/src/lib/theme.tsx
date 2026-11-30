/**
 * 主题：跟随系统 / 浅色 / 深色。
 *
 * 「自动」是默认值——人晚上用眼睛不该被纯白屏刺到，白天也不该被迫看深色。
 * 用户一旦手动选择，就记住它，不再跟随系统；选择本身是他明确表达的偏好。
 *
 * 实现上只做一件事：给 <html> 写 data-theme，颜色由 index.css 的 CSS 变量切换。
 * 组件里不出现 dark: 变体，避免两套颜色在每个文件里各写一遍、长期必然走样。
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type ThemeMode = 'auto' | 'light' | 'dark'
type Resolved = 'light' | 'dark'

const STORAGE_KEY = 'cgos.theme'

type ThemeCtx = {
  mode: ThemeMode
  resolved: Resolved
  setMode: (m: ThemeMode) => void
}

const Ctx = createContext<ThemeCtx | null>(null)

function systemPrefers(): Resolved {
  if (typeof window === 'undefined' || !window.matchMedia) return 'dark'
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'
}

function readStored(): ThemeMode {
  if (typeof localStorage === 'undefined') return 'auto'
  const v = localStorage.getItem(STORAGE_KEY)
  return v === 'light' || v === 'dark' || v === 'auto' ? v : 'auto'
}

function apply(resolved: Resolved) {
  const root = document.documentElement
  root.setAttribute('data-theme', resolved)
  root.style.colorScheme = resolved
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<ThemeMode>(readStored)
  const [system, setSystem] = useState<Resolved>(systemPrefers)

  // 系统主题变化时只在 auto 下响应；手动选定的颜色不该被系统改掉
  useEffect(() => {
    if (!window.matchMedia) return
    const mq = window.matchMedia('(prefers-color-scheme: light)')
    const onChange = () => setSystem(mq.matches ? 'light' : 'dark')
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  const resolved: Resolved = mode === 'auto' ? system : mode

  useEffect(() => {
    apply(resolved)
  }, [resolved])

  const value = useMemo<ThemeCtx>(
    () => ({
      mode,
      resolved,
      setMode: (m) => {
        setModeState(m)
        try {
          localStorage.setItem(STORAGE_KEY, m)
        } catch {
          // 隐私模式下 localStorage 不可写；本次会话仍然生效
        }
      },
    }),
    [mode, resolved],
  )

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useTheme(): ThemeCtx {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useTheme 必须在 ThemeProvider 内使用')
  return ctx
}
