import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import {
  workflowHActionConfirmationBody,
  workflowHDynamicConfirmationBody,
  workflowHPreviewBody,
  type WorkflowHPreview,
} from '../../lib/director'
import { CommandCenter } from './CommandCenter'

const actionPreview: WorkflowHPreview = {
  kind: 'action',
  action: 'script_review',
  action_label: '审核脚本',
  dynamic_mode: null,
  objective: '审核已选脚本',
  reason: '用户明确要求审核脚本',
  missing_fields: [],
  project_id: 'p-1',
  content_id: 'c-1',
  draft_id: null,
  steps: [],
  warnings: [],
  binding_sha256: 'a'.repeat(64),
  content_version_id: 'v-1',
  preview_task: {
    task_id: 't-1',
    status: 'succeeded',
    provider: 'mock',
    model: 'mock-model',
    prompt_tokens: 12,
    completion_tokens: 6,
    cost_usd: 0,
  },
  creates_business_plan: false,
  creates_business_tasks: false,
  requires_human_confirmation: true,
  requires_plan_approval: true,
}

const dynamicPreview: WorkflowHPreview = {
  ...actionPreview,
  kind: 'dynamic',
  action: null,
  action_label: null,
  dynamic_mode: 'content',
  objective: '推进内容',
  content_id: null,
  content_version_id: null,
  draft_id: 'b'.repeat(64),
  steps: [{ key: 'quality', label: '内容质检', purpose: '检查脚本', depends_on: [] }],
}

describe('Workflow H request helpers', () => {
  it('sends only explicit project and content selections', () => {
    expect(workflowHPreviewBody('  审核脚本 ', 'p-1', '')).toEqual({ instruction: '审核脚本', project_id: 'p-1' })
    expect(workflowHPreviewBody('生成选题', '', '')).toEqual({ instruction: '生成选题' })
  })

  it('replays exactly the reviewed action, version and token', () => {
    expect(workflowHActionConfirmationBody(actionPreview, '审核脚本')).toEqual({
      instruction: '审核脚本',
      project_id: 'p-1',
      content_id: 'c-1',
      binding_sha256: 'a'.repeat(64),
      action: 'script_review',
      objective: '审核已选脚本',
      content_version_id: 'v-1',
    })
    expect(() => workflowHActionConfirmationBody(dynamicPreview, '推进')).toThrow('只有动作预览')
  })

  it('replays the server draft rather than inventing a step list', () => {
    const body = workflowHDynamicConfirmationBody(dynamicPreview, '推进内容', false)
    expect(body).toEqual({
      instruction: '推进内容',
      project_id: 'p-1',
      binding_sha256: 'a'.repeat(64),
      mode: 'content',
      objective: '推进内容',
      draft_id: 'b'.repeat(64),
      include_research: false,
    })
    expect(body).not.toHaveProperty('steps')
    expect(body).not.toHaveProperty('workflow_key')
  })
})

describe('Command Center Workflow H UI', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('offers the explicit preview flow to editors', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={{
            me: { user: { id: 'u', email: 'u@example.com', display_name: '编辑' }, memberships: [] },
            loading: false,
            workspace: {
              workspace: { id: 'ws', name: '远山如', slug: 'ys', timezone: 'Asia/Shanghai', created_at: '' },
              role: 'editor',
            },
            memberships: [],
            login: async () => undefined,
            register: async () => undefined,
            logout: async () => undefined,
            refreshMe: async () => undefined,
            selectWorkspace: () => undefined,
          }}
        >
          <CommandCenter ws="ws" />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('自然语言指令 · 仅解析预览')
    expect(html).toContain('不会创建计划或业务任务')
    expect(html).toContain('解析指令（会调用模型）</button>')
    expect(html).not.toContain('确认创建待批准计划</button>')
  })

  it('keeps model parsing unavailable to viewers', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const html = renderToStaticMarkup(
      <QueryClientProvider client={client}>
        <AuthContext.Provider
          value={{
            me: { user: { id: 'v', email: 'v@example.com', display_name: null }, memberships: [] },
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
          <CommandCenter ws="ws" />
        </AuthContext.Provider>
      </QueryClientProvider>,
    )
    expect(html).toContain('解析指令需要 editor 及以上权限')
    expect(html).not.toContain('解析指令（会调用模型）</button>')
  })
})
