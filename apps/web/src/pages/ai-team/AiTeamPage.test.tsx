import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import { AiTeamPage } from './AiTeamPage'

vi.mock('./CommandCenter', () => ({ CommandCenter: () => <div /> }))
vi.mock('./DynamicPlanner', () => ({ DynamicPlanner: () => <div /> }))
vi.mock('./TaskDetailPage', () => ({ TaskDetailPage: () => <div /> }))
vi.mock('./EvaluationCenter', () => ({ EvaluationCenter: () => <div /> }))
vi.mock('./SkillsLibrary', () => ({ SkillsLibrary: () => <div /> }))
vi.mock('./FeedbackSummaryPanel', () => ({ FeedbackSummaryPanel: () => <div /> }))
vi.mock('./AiSettings', () => ({ AiSettings: () => <div /> }))
vi.mock('./UsagePanel', () => ({ UsagePanel: () => <div /> }))
vi.mock('../knowledge/MemoryPanel', () => ({ MemoryPanel: () => <div /> }))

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

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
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
          <AiTeamPage />
        </AuthContext.Provider>
      </QueryClientProvider>
    </MemoryRouter>,
  )
}

describe('AI team page', () => {
  beforeEach(() => {
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => (key === 'cgos.workspace' ? 'ws-1' : null),
      setItem: () => undefined,
      removeItem: () => undefined,
    })
  })

  it('opens on the command center and exposes the complete console tabs', () => {
    const html = renderPage()
    expect(html).toContain('AI 内容团队')
    for (const label of ['Command Center', 'Agent 团队', '评测中心', 'Skills 库', 'Knowledge &amp; Memory', 'AI 设置']) {
      expect(html).toContain(label)
    }
  })
})
