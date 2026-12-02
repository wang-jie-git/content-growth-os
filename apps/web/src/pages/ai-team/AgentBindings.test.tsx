import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthContext } from '../../lib/auth'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { evaluateAgentRun, evaluationCreateBody } from '../../lib/agent-console'
import { SkillsLibrary } from './SkillsLibrary'

// Lightweight server-render smoke test: the page must not throw before data resolves.
// Behavior checks here are pure functions so they do not pretend to cover browser flows.
describe('agent console helpers', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('builds only the server-owned evaluation fields', () => {
    expect(evaluationCreateBody('content_strategist', {
      key: 'v1/strategy_generate',
      task_type: 'strategy_generate',
    })).toEqual({
      agent_key: 'content_strategist',
      task_type: 'strategy_generate',
      suite_key: 'v1/strategy_generate',
    })
  })

  it('labels an unknown suite instead of guessing a task type', () => {
    expect(evaluateAgentRun('content_strategist', undefined)).toBeNull()
  })

  it('renders the read-only empty state without throwing', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={{ me: null, loading: false, workspace: null, memberships: [], login: async () => undefined, register: async () => undefined, logout: async () => undefined, refreshMe: async () => undefined, selectWorkspace: () => undefined }}>
          <SkillsLibrary ws="ws" isAdmin={false} />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('Skill 是可版本化的声明式提示与检查表')
    expect(html).not.toContain('新建 Skill 版本')
  })
})

describe('evaluation regression labels', () => {
  it('calls the result evidence, never a deployment gate', async () => {
    const { regressionSummaryText, regressionStatusLabel } = await import('../../lib/agent-console')
    expect(regressionStatusLabel('regressed')).toBe('发现退化')
    expect(regressionSummaryText({ status: 'regressed', cases: [{ status: 'regressed' }, { status: 'unchanged' }] }))
      .toContain('不是部署门禁')
    expect(regressionSummaryText({ status: 'unchanged', cases: [] })).toContain('不是部署门禁')
  })
})
