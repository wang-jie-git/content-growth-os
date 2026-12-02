import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import { SettingsPage } from './SettingsPage'

function render(role: string) {
  const workspace = {
    workspace: { id: 'ws-1', name: '远山如', slug: 'ys', timezone: 'Asia/Shanghai', created_at: '2026-01-01T00:00:00Z' },
    role,
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return renderToStaticMarkup(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={{
            me: { user: { id: 'u-1', email: 'owner@example.com', display_name: '主理人' }, memberships: [workspace] },
            loading: false,
            workspace,
            memberships: [workspace],
            login: async () => undefined,
            register: async () => undefined,
            logout: async () => undefined,
            refreshMe: async () => undefined,
            selectWorkspace: () => undefined,
          }}
        >
          <SettingsPage />
        </AuthContext.Provider>
      </QueryClientProvider>
    </MemoryRouter>,
  )
}

describe('settings page', () => {
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => (key === 'cgos.workspace' ? 'ws-1' : null),
    setItem: () => undefined,
    removeItem: () => undefined,
  })

  it('shows the profile editor and audit trail to an owner', () => {
    const html = render('owner')
    expect(html).toContain('个人资料')
    expect(html).toContain('保存资料')
    expect(html).toContain('修改密码')
    expect(html).toContain('确认新密码')
    expect(html).toContain('审计日志')
    expect(html).toContain('团队与权限')
    expect(html).toContain('添加成员')
    expect(html).toContain('API 版本')
    expect(html).toContain('前端版本')
  })

  it('hides the audit trail from a viewer', () => {
    const html = render('viewer')
    expect(html).not.toContain('审计日志')
    expect(html).not.toContain('团队与权限')
  })

  it('offers workspace export only to owners and admins', () => {
    const ownerHtml = render('owner')
    expect(ownerHtml).toContain('导出工作区数据（JSON）')
    expect(ownerHtml).toContain('不能替代 PostgreSQL 整库备份')
    expect(render('editor')).not.toContain('导出工作区数据（JSON）')
    expect(render('viewer')).not.toContain('导出工作区数据（JSON）')
  })
})
