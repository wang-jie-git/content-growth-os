import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AuthContext } from '../../lib/auth'
import type { Membership } from '../../lib/api-client'
import { KnowledgePage } from './KnowledgePage'

const workspace = {
  workspace: { id: 'ws-1', name: '远山如', slug: 'ys', timezone: 'Asia/Shanghai', created_at: '2026-01-01T00:00:00Z' },
  role: 'owner',
} satisfies Membership

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  })
  client.setQueryData(['knowledge', 'ws-1', 'all', false, '', 0], {
    items: [],
    total: 0,
    next_cursor: null,
  })
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <AuthContext.Provider
        value={{
          me: null,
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
        <KnowledgePage />
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}

describe('KnowledgePage', () => {
  it('offers a literal search and does not call it semantic search', () => {
    const html = renderPage()
    expect(html).toContain('aria-label="检索经验"')
    expect(html).toContain('检索标题或正文')
    expect(html).toContain('还没有经验')
    expect(html).not.toContain('语义搜索')
  })
})
