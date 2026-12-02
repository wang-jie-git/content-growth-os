import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { AuthContext } from '../../lib/auth'
import type { AgentCard, EvalSuite, Page } from '../../lib/api-client'
import { EvaluationCenter } from './EvaluationCenter'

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

const suites: EvalSuite[] = [
  { key: 'v1/strategy_generate', task_type: 'strategy_generate', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/script_generate', task_type: 'script_generate', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/script_variants', task_type: 'script_variants', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/research_brief', task_type: 'research_brief', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/diagnosis', task_type: 'diagnosis', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/knowledge_extraction', task_type: 'knowledge_extraction', rubric_version: 'deterministic-schema-v1' },
  { key: 'v1/ai_quality_audit', task_type: 'ai_quality_audit', rubric_version: 'deterministic-schema-v1' },
]

const agents: AgentCard[] = [
  {
    agent_key: 'content_strategist',
    name: '内容策略',
    description: '',
    category: '',
    version: '1',
    task_types: ['strategy_generate'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
  {
    agent_key: 'script_writer',
    name: '脚本撰写',
    description: '',
    category: '',
    version: '1',
    task_types: ['script_generate', 'script_variants'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
  {
    agent_key: 'content_researcher',
    name: '研究 Agent',
    description: '',
    category: '',
    version: '1',
    task_types: ['research_brief'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
  {
    agent_key: 'diagnostician',
    name: '诊断 Agent',
    description: '',
    category: '',
    version: '1',
    task_types: ['diagnosis'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
  {
    agent_key: 'knowledge_curator',
    name: '知识沉淀 Agent',
    description: '',
    category: '',
    version: '1',
    task_types: ['knowledge_extraction'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
  {
    agent_key: 'ai_quality_auditor',
    name: 'AI 质量审计 Agent',
    description: '',
    category: '',
    version: '1',
    task_types: ['ai_quality_audit'],
    artifact_type: '',
    allowed_tools: [],
    human_review_policy: 'required',
    default_max_tokens: 1000,
    default_timeout_seconds: 30,
    enabled: true,
  },
]

function makePage<T>(items: T[]): Page<T> {
  return { items, next_cursor: null, total: items.length }
}

async function renderCenter() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
  const view = (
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
        <EvaluationCenter ws="ws-1" />
      </AuthContext.Provider>
    </QueryClientProvider>
  )
  await client.fetchQuery({ queryKey: ['eval-suites', 'ws-1'], queryFn: async () => makePage(suites) })
  await client.fetchQuery({ queryKey: ['agents', 'ws-1'], queryFn: async () => makePage(agents) })
  return renderToStaticMarkup(view)
}

describe('EvaluationCenter', () => {
  it('renders every suite returned by the API', async () => {
    const html = await renderCenter()
    for (const suite of suites) {
      expect(html).toContain(suite.key)
    }
    expect(html).toContain('生成策略')
    expect(html).toContain('核心内容生产')
    expect(html).toContain('洞察与证据边界')
    expect(html).toContain('质量与发布边界')
    expect(html).toContain('离线回归基线，不代表线上模型质量')
  })
})
