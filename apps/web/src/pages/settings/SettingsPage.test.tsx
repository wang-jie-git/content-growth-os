import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import { SettingsPage } from './SettingsPage'

const memberships = [
  {
    workspace: { id: 'ws-1', name: '远山如', slug: 'ys', timezone: 'Asia/Shanghai', created_at: '2026-01-01T00:00:00Z' },
    role: 'owner',
  },
]

function render(role: string) {
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => (key === 'cgos.workspace' ? 'ws-1' : null),
    setItem: () => undefined,
    removeItem: () => undefined,
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <AuthContext.Provider
        value={{
          me: { user: { id: 'u-1', email: 'owner@example.com', display_name: '主理人' }, memberships: [{ ...memberships[0], role }] },
          loading: false,
          workspace: { ...memberships[0], role },
          memberships: [{ ...memberships[0], role }],
          login: async () => undefined,
          register: async () => undefined,
          logout: async () => undefined,
          refreshMe: async () => undefined,
          selectWorkspace: () => undefined,
        }}
      >
        <SettingsPage />
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}

describe('settings account surfaces', () => {
  it('shows the profile editor and audit trail to an owner', () => {
    const html = render('owner')
    expect(html).toContain('个人资料')
    expect(html).toContain('保存资料')
    expect(html).toContain('审计日志')
  })

  it('hides the audit trail from a viewer', () => {
    const html = render('viewer')
    expect(html).not.toContain('审计日志')
  })
})
