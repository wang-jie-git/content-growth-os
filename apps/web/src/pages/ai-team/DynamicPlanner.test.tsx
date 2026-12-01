import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import {
  canCreateStandalone,
  dynamicFactLabel,
  dynamicNodeBody,
  dynamicProposalBody,
  type DynamicStep,
} from '../../lib/director'
import { DynamicPlanner } from './DynamicPlanner'

const root: DynamicStep = {
  key: 'trend',
  label: '趋势研究',
  purpose: '读取项目证据',
  agent_key: 'trend_researcher',
  task_type: 'trend_research',
  depends_on: [],
  preflight: 'ready',
  missing_tools: [],
}
const dependent: DynamicStep = { ...root, key: 'quality', depends_on: ['trend'] }

describe('Dynamic planner request helpers', () => {
  it('builds the server-owned draft-bound shape without inventing a step', () => {
    expect(dynamicProposalBody('p-1', 'a'.repeat(64), ' 推进 ', 'content', false)).toEqual({
      project_id: 'p-1',
      draft_id: 'a'.repeat(64),
      objective: '推进',
      mode: 'content',
      include_research: false,
    })
    expect(dynamicNodeBody('p-1', 'a'.repeat(64), 'trend', '研究', 'auto')).toMatchObject({
      step_key: 'trend',
      mode: 'auto',
      include_research: true,
    })
  })

  it('only enables standalone plans for independent steps', () => {
    expect(canCreateStandalone(root)).toBe(true)
    expect(canCreateStandalone(dependent)).toBe(false)
    expect(canCreateStandalone({ ...root, depends_on: ['research'] }, true)).toBe(false)
    expect(canCreateStandalone({ ...root, depends_on: ['research'] }, false)).toBe(true)
  })

  it('renders facts honestly', () => {
    expect(dynamicFactLabel('brand_profile_approved', true)).toEqual({ label: '品牌 DNA 已批准', value: '是' })
    expect(dynamicFactLabel('contents', 0)).toEqual({ label: '内容数', value: '0' })
    expect(dynamicFactLabel('strategy_status', null)).toEqual({ label: '策略状态', value: '无' })
  })
})

describe('Dynamic planner rendering', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('describes bounded planning and offers no create button to a viewer', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={{
            me: null,
            loading: false,
            workspace: {
              workspace: { id: 'ws', name: '远山如', slug: 'ys', timezone: 'Asia/Shanghai', created_at: '' },
              role: 'viewer',
            },
            memberships: [],
            login: async () => undefined,
            register: async () => undefined,
            logout: async () => undefined,
            refreshMe: async () => undefined,
            selectWorkspace: () => undefined,
          }}
        >
          <DynamicPlanner ws="ws" />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('有界动态规划，不是无限自主循环')
    expect(html).not.toContain('创建待批准计划</button>')
  })
})
