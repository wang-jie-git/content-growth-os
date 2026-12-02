import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthContext } from '../../lib/auth'
import { describe, expect, it, vi } from 'vitest'
import { FeedbackSummaryPanel } from './FeedbackSummaryPanel'

describe('feedback summary panel', () => {
  it('labels citation judgements as observational evidence', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={{ me: null, loading: false, workspace: { workspace: { id: 'ws', name: '工作区', slug: 'ws', timezone: 'Asia/Shanghai', created_at: '' }, role: 'editor' }, memberships: [], login: async () => undefined, register: async () => undefined, logout: async () => undefined, refreshMe: async () => undefined, selectWorkspace: () => undefined }}>
          <FeedbackSummaryPanel />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('引用判断汇总')
    expect(html).toContain('不是质量分、因果采纳率或自动优化依据')
  })
})
