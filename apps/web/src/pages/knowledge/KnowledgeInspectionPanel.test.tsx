import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import type { Membership } from '../../lib/api-client'
import type { KnowledgeInspection } from '../../lib/knowledge-types'
import { KnowledgeInspectionPanel } from './KnowledgeInspectionPanel'

const auth = {
  me: null,
  loading: false,
  workspace: { workspace: { id: 'ws-1', name: '远山如', slug: 'ysr', timezone: 'Asia/Shanghai', created_at: '2026-12-01T00:00:00Z' }, role: 'owner' } satisfies Membership,
  memberships: [],
  login: async () => undefined,
  register: async () => undefined,
  logout: async () => undefined,
  refreshMe: async () => undefined,
  selectWorkspace: () => undefined,
}

const sample: KnowledgeInspection = {
  knowledge_id: 'item-1',
  context_eligible: false,
  provenance: [{ id: 'src-1', status: 'missing', title: null, detail: '在当前工作区找不到对应记录' }],
  provenance_summary: { total: 1, resolved: 0, broken: 1, stale: 0, missing_source: false },
  replacement: null,
  conflicts: [],
  checked_at: '2026-12-01T00:00:00Z',
}

function render(data: KnowledgeInspection | null) {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
        // Pre-fill the exact query key so SSR renders the resolved state deterministically.
        ...(data ? { initialData: data } : {}),
      },
    },
  })
  if (data) client.setQueryData(['knowledge-inspection', 'ws-1', 'item-1'], data)
  return renderToStaticMarkup(
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={auth}>
        <KnowledgeInspectionPanel itemId="item-1" />
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
}

describe('KnowledgeInspectionPanel', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('renders a loading state before data resolves', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    expect(render(null)).toContain('正在检查引用与冲突')
  })

  it('surfaces broken references as evidence, never as a quality gate', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const html = render(sample)
    expect(html).toContain('引用与冲突检查')
    expect(html).toContain('断链')
    expect(html).toContain('需人工查看')
    expect(html).toContain('不会修改知识')
    expect(html).not.toContain('质量门禁')
  })

  it('shows an explicit superseding item and opposing claims', () => {
    vi.stubGlobal('localStorage', { getItem: () => null, setItem: () => undefined, removeItem: () => undefined })
    const html = render({
      ...sample,
      provenance: [{ id: null, status: 'manual', title: null, detail: '人工录入，无外部出处' }],
      provenance_summary: { total: 1, resolved: 0, broken: 0, stale: 0, missing_source: false },
      replacement: { id: 'new-1', title: '新经验', detail: '已显式声明取代' },
      conflicts: [
        {
          rule: 'opposing_direction',
          severity: 'warning',
          other_id: 'other-1',
          other_title: '另一条经验',
          mine: '点击率 提高 20%',
          other: '点击率 降低 15%',
          detail: '可能因适用条件不同',
        },
      ],
    })
    expect(html).toContain('新经验')
    expect(html).toContain('另一条经验')
    expect(html).toContain('方向相反')
  })
})
