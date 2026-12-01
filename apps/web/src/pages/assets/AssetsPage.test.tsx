import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import { AssetsPage } from './AssetsPage'

describe('assets page', () => {
  it('renders the upload entry and metadata guidance', () => {
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => (key === 'cgos.workspace' ? 'ws-1' : null),
      setItem: () => undefined,
      removeItem: () => undefined,
    })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const workspace = {
      workspace: {
        id: 'ws-1',
        name: '远山如',
        slug: 'ys',
        timezone: 'Asia/Shanghai',
        created_at: '2026-01-01T00:00:00Z',
      },
      role: 'owner',
    }
    const html = renderToStaticMarkup(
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
            <AssetsPage />
          </AuthContext.Provider>
        </QueryClientProvider>
      </MemoryRouter>,
    )
    expect(html).toContain('资产中心')
    expect(html).toContain('选择文件')
    expect(html).toContain('封面、成片、素材')
  })
})
