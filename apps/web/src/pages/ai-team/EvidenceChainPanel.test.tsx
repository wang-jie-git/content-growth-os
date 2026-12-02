import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthContext } from '../../lib/auth'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { EvidenceChainPanel } from './EvidenceChainPanel'

describe('AI evidence chain panel', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('renders a read-only boundary statement without throwing', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={{ me: null, loading: false, workspace: null, memberships: [], login: async () => undefined, register: async () => undefined, logout: async () => undefined, refreshMe: async () => undefined, selectWorkspace: () => undefined }}>
          <EvidenceChainPanel ws="ws" />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('AI 证据链总览 · 只读')
    expect(html).toContain('不拦截内容任务')
    expect(html).toContain('不是部署门禁')
    expect(html).toContain('不代表线上模型质量')
    expect(html).not.toContain('>启用<')
    expect(html).not.toContain('运行评测</button>')
  })
})
