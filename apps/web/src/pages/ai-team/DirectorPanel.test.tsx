import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { AuthContext } from '../../lib/auth'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { isAwaitingApproval, proposalBody, proposalError } from '../../lib/director'
import { CommandCenter } from './CommandCenter'

describe('Director command center helpers', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('builds the server-owned proposal shape and trims the objective', () => {
    expect(proposalBody('script', '  写一条脚本  ', 'p-1')).toEqual({
      action: 'script',
      objective: '写一条脚本',
      project_id: 'p-1',
    })
  })

  it('sends content_id only when explicitly selected', () => {
    expect(proposalBody('script_review', '审核脚本', 'p-1', 'c-1')).toEqual({
      action: 'script_review',
      objective: '审核脚本',
      project_id: 'p-1',
      content_id: 'c-1',
    })
  })

  it('sends auto_revise only for the bounded loop, and never by default', () => {
    expect(proposalBody('script_revision_loop', '审核并返修', 'p-1', 'c-1', true)).toEqual({
      action: 'script_revision_loop',
      objective: '审核并返修',
      project_id: 'p-1',
      content_id: 'c-1',
      auto_revise: true,
    })
    expect(proposalBody('script_revision_loop', '审核并返修', 'p-1', 'c-1')).not.toHaveProperty('auto_revise')
    expect(proposalBody('script_review', '审核脚本', 'p-1', 'c-1', true)).not.toHaveProperty('auto_revise')
  })

  it('surfaces the server allow-list and never treats pending as done', () => {
    expect(
      proposalError({ message: '不支持的动作', details: { allowed_actions: ['script', 'topics'] } }),
    ).toBe('不支持的动作；可用动作：script、topics')
    expect(isAwaitingApproval({ plan_id: 'x', status: 'awaiting_approval', workflow_key: 'write_script', workflow_template_version: 1, workflow_template_sha256: '', detail_url: '', project_id: null, auto_revision_at: null, auto_revision_estimate: null })).toBe(true)
    expect(isAwaitingApproval(undefined)).toBe(false)
  })

  it('renders the read-only empty state without a create action', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={{ me: null, loading: false, workspace: null, memberships: [], login: async () => undefined, register: async () => undefined, logout: async () => undefined, refreshMe: async () => undefined, selectWorkspace: () => undefined }}>
          <CommandCenter ws="ws" />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('受控计划提案，不是自主执行')
    expect(html).toContain('AI 证据链总览 · 只读')
    expect(html).toContain('不拦截内容任务、不是部署门禁，也不代表线上模型质量')
    expect(html).not.toContain('生成计划提案</button>')
  })
})

describe('Director command center submission guards', () => {
  it('omits project_id for workspace-level briefs and never invents a content target', () => {
    const brief = proposalBody('director_brief', '列出下一步动作', '', undefined)
    expect(brief).toEqual({ action: 'director_brief', objective: '列出下一步动作' })
    expect(brief).not.toHaveProperty('content_id')
    expect(proposalBody('script_review', '审核脚本', 'p-1', '', true)).not.toHaveProperty('content_id')
  })
})
