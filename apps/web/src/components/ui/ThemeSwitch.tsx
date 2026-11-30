/**
 * 主题切换：自动 → 浅色 → 深色 → 自动。
 *
 * 做成循环按钮而不是下拉框：只有三个状态，下拉需要两次点击才完成一次切换。
 * 当前状态用文字直接写出来（「跟随系统」/「浅色」/「深色」），
 * 不靠图标猜——图标在这套界面里本来就少，突然多一个反而要学。
 */
import { useTheme, type ThemeMode } from '../../lib/theme'

const ORDER: ThemeMode[] = ['auto', 'light', 'dark']
const LABEL: Record<ThemeMode, string> = { auto: '跟随系统', light: '浅色', dark: '深色' }

export function ThemeSwitch() {
  const { mode, resolved, setMode } = useTheme()
  const next = ORDER[(ORDER.indexOf(mode) + 1) % ORDER.length]

  return (
    <button
      type="button"
      onClick={() => setMode(next)}
      title={`当前：${LABEL[mode]}${mode === 'auto' ? `（系统为${resolved === 'light' ? '浅色' : '深色'}）` : ''}，点击切换到${LABEL[next]}`}
      className="mt-2 flex w-full items-center justify-between rounded px-1 py-1.5 text-[11.5px] text-fg-muted transition-colors hover:bg-ink-800/60 hover:text-mist-300"
    >
      <span>主题</span>
      <span className="flex items-center gap-1.5">
        {mode === 'auto' ? (
          <span className="text-[10.5px] text-fg-faint">系统{resolved === 'light' ? '浅' : '深'}</span>
        ) : null}
        {LABEL[mode]}
      </span>
    </button>
  )
}
