import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  Skeleton,
  formatTime,
  inputClass,
} from '../../components/ui/primitives'
import { cx } from '../../components/ui/primitives'
import {
  request,
  type AgentCard,
  type AgentSkill,
  type AgentSkillBinding,
  type AgentSkillDetail,
  type Page,
} from '../../lib/api-client'
import { useAuth } from '../../lib/auth'
import { agentLabel, skillLabel } from '../../lib/labels'
import { Pager } from './EvaluationCenter'

const PAGE = 20
const OUTPUT_SCHEMAS = ['content_strategy', 'topic_batch', 'script', 'script_review', 'platform_copy']
const OUTPUT_LABELS: Record<string, string> = {
  content_strategy: '内容策略', topic_batch: '选题批次', script: '脚本', script_review: '脚本审核', platform_copy: '平台格式',
}
const DEFAULT_RUBRIC = JSON.stringify({ must: ['遵守输出结构'], reject: ['编造事实'] }, null, 2)

export function SkillsLibrary({ ws, isAdmin: forcedAdmin }: { ws: string; isAdmin?: boolean }) {
  const { workspace } = useAuth()
  const isAdmin = forcedAdmin ?? (workspace?.role === 'admin' || workspace?.role === 'owner')
  const [view, setView] = useState<'catalog' | 'bindings'>('catalog')
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="max-w-2xl text-[12.5px] leading-relaxed text-fg-muted">
          技能是可版本化的声明式提示与检查表，只能补充智能体的任务说明；不授予工具、权限，不修改审批策略，也不会自动生成或启用。
        </p>
        <div className="flex gap-1 rounded-md border border-ink-700 p-0.5 text-[12px]">
          {([['catalog', '技能目录'], ['bindings', '智能体绑定']] as const).map(([k, label]) => (
            <button key={k} onClick={() => setView(k)} className={cx('rounded px-3 py-1.5', view === k ? 'bg-ink-700 text-mist-100' : 'text-fg-muted')}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {view === 'catalog' ? <SkillCatalog ws={ws} isAdmin={isAdmin} /> : <SkillBindings ws={ws} isAdmin={isAdmin} />}
    </div>
  )
}

function SkillCatalog({ ws, isAdmin }: { ws: string; isAdmin: boolean }) {
  const qc = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [bundleError, setBundleError] = useState<string | null>(null)
  const [form, setForm] = useState({ skill_key: '', version: '1', title: '', instruction: '', output_schema_name: 'script', rubric: DEFAULT_RUBRIC })
  const [formError, setFormError] = useState<string | null>(null)

  const catalog = useQuery({
    queryKey: ['skill-catalog', ws],
    queryFn: () => request<{ skill_key: string }[]>(`/api/v1/workspaces/${ws}/agent-skill-catalog`),
  })
  const skills = useQuery({
    queryKey: ['agent-skills', ws, offset],
    queryFn: () => request<Page<AgentSkill>>(`/api/v1/workspaces/${ws}/agent-skills`, { params: { limit: PAGE, offset } }),
  })
  const installBundle = useMutation({
    mutationFn: (bundle: 'starter-creation-skills-v1' | 'platform-specific-creation-skills-v1') => request<AgentSkill[]>('/api/v1/workspaces/' + ws + '/agent-skill-bundles/install', {
      method: 'POST',
      body: { bundle },
    }),
    onSuccess: () => {
      setBundleError(null)
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['agent-skills', ws] })
      void qc.invalidateQueries({ queryKey: ['agent-skill-bindings', ws] })
    },
    onError: (error) => setBundleError(error instanceof Error ? error.message : '安装失败'),
  })

  const detail = useQuery({
    queryKey: ['agent-skill', ws, selected],
    queryFn: () => request<AgentSkillDetail>(`/api/v1/workspaces/${ws}/agent-skills/${selected}`),
    enabled: Boolean(selected),
  })
  const create = useMutation({
    mutationFn: () => {
      let rubric: unknown
      try {
        rubric = JSON.parse(form.rubric)
      } catch {
        throw new Error('评分标准必须是合法业务数据格式')
      }
      if (!rubric || typeof rubric !== 'object' || Array.isArray(rubric)) throw new Error('评分标准必须是业务数据对象')
      return request<AgentSkillDetail>(`/api/v1/workspaces/${ws}/agent-skills`, {
        method: 'POST',
        body: {
          skill_key: form.skill_key,
          version: Number(form.version),
          title: form.title,
          instruction: form.instruction,
          output_schema_name: form.output_schema_name,
          input_schema: {},
          rubric,
          examples: [],
        },
      })
    },
    onSuccess: (data) => {
      setShowCreate(false)
      setSelected(data.id)
      setOffset(0)
      setForm((f) => ({ ...f, title: '', instruction: '' }))
      void qc.invalidateQueries({ queryKey: ['agent-skills', ws] })
      void qc.invalidateQueries({ queryKey: ['agent-skill-bindings', ws] })
    },
  })

  const submit = () => {
    setFormError(null)
    if (!form.skill_key || !form.title.trim() || !form.instruction.trim()) {
      setFormError('请选择已登记技能键，并填写标题与指令')
      return
    }
    create.mutate()
  }

  return (
    <div className="space-y-3">
      {isAdmin ? (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="outline" loading={installBundle.isPending} onClick={() => installBundle.mutate('starter-creation-skills-v1')}>安装通用创作技能包</Button>
          <Button size="sm" variant="outline" loading={installBundle.isPending} onClick={() => installBundle.mutate('platform-specific-creation-skills-v1')}>安装平台专项技能包</Button>
          <Button size="sm" variant="outline" onClick={() => setShowCreate((v) => !v)}>{showCreate ? '收起表单' : '新建技能版本'}</Button>
        </div>
      ) : null}
      {bundleError ? <p className="text-[12px] text-ember-400">技能包安装失败：{bundleError}</p> : null}
      {isAdmin ? null : <p className="text-[12px] text-fg-muted">只读：创建技能版本与绑定需要管理员权限。</p>}
      {showCreate && isAdmin ? (
        <Card className="p-4">
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="技能键">
              <select className={inputClass} value={form.skill_key} onChange={(e) => setForm({ ...form, skill_key: e.target.value })}>
                <option value="">选择目录中的技能键</option>
                {(catalog.data ?? []).map((c) => <option key={c.skill_key} value={c.skill_key}>{c.skill_key}</option>)}
              </select>
            </Field>
            <Field label="版本" hint="已存在的版本号会返回 409；修改内容请创建新版本。">
              <input className={inputClass} type="number" min={1} value={form.version} onChange={(e) => setForm({ ...form, version: e.target.value })} />
            </Field>
            <Field label="输出结构">
              <select className={inputClass} value={form.output_schema_name} onChange={(e) => setForm({ ...form, output_schema_name: e.target.value })}>
                {OUTPUT_SCHEMAS.map((s) => <option key={s} value={s}>{OUTPUT_LABELS[s]}（{s}）</option>)}
              </select>
            </Field>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <Field label="标题">
              <input className={inputClass} maxLength={160} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </Field>
            <Field label="指令" hint="最多 12000 字；不得包含 HTML 或可执行扩展。">
              <textarea className={cx(inputClass, 'min-h-24 resize-y')} maxLength={12000} value={form.instruction} onChange={(e) => setForm({ ...form, instruction: e.target.value })} />
            </Field>
          </div>
          <div className="mt-3">
            <Field label="评分标准（数据对象）" hint="只作为检查表进入提示，不改变输出结构；不允许代码或引用语法。">
              <textarea className={cx(inputClass, 'min-h-28 resize-y font-mono text-[12px]')} value={form.rubric} onChange={(e) => setForm({ ...form, rubric: e.target.value })} />
            </Field>
          </div>
          {formError || create.isError ? (
            <p className="mt-2 text-[12px] text-ember-400">{formError ?? (create.error instanceof Error ? create.error.message : '创建失败')}</p>
          ) : null}
          {create.isSuccess ? <p className="mt-2 text-[12px] text-moss-400">已创建不可变版本 v{create.data.version}，尚未绑定到任何智能体。</p> : null}
          <div className="mt-3 flex justify-end"><Button size="sm" loading={create.isPending} onClick={submit}>创建版本</Button></div>
        </Card>
      ) : null}

      {catalog.isError ? <ErrorState error={catalog.error} onRetry={() => void catalog.refetch()} /> : null}
      <div className="grid gap-4 xl:grid-cols-[1.1fr_1fr]">
        <section className="space-y-2">
          {skills.isLoading ? <Skeleton className="h-48" /> : skills.isError ? (
            <ErrorState error={skills.error} onRetry={() => void skills.refetch()} />
          ) : (skills.data?.items.length ?? 0) === 0 ? (
            <EmptyState title="还没有技能版本" body={isAdmin ? '从已登记目录创建一个版本后，才会出现在这里。' : '管理员创建版本后，可在这里查看指令、评分标准与示例。'} />
          ) : (
            <div className="overflow-hidden rounded-xl border border-ink-700">
              <table className="w-full text-left text-[12.5px]">
                <thead className="bg-ink-900/80 text-[11px] text-fg-muted"><tr><th className="px-3 py-2">技能 / 版本</th><th className="px-3 py-2">输出</th><th className="px-3 py-2">哈希</th><th className="px-3 py-2">创建</th></tr></thead>
                <tbody className="divide-y divide-ink-800">
                  {skills.data?.items.map((s) => (
                    <tr key={s.id} className={cx('cursor-pointer bg-ink-900/30 hover:bg-ink-800/60', selected === s.id && 'bg-ink-800/80')} onClick={() => setSelected(s.id)}>
                      <td className="px-3 py-2.5"><p className="text-mist-100">{s.title}</p><p className="font-mono text-[11px] text-fg-muted">{s.skill_key} · v{s.version}</p></td>
                      <td className="px-3 py-2.5 text-mist-300">{OUTPUT_LABELS[s.output_schema_name] ?? s.output_schema_name}</td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-fg-muted" title={s.content_sha256}>{s.content_sha256.slice(0, 10)}</td>
                      <td className="px-3 py-2.5 text-fg-muted">{formatTime(s.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pager total={skills.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
        </section>
        <section className="space-y-2">
          <h2 className="font-display text-[17px] text-mist-100">技能契约</h2>
          {!selected ? (
            <Card className="p-6 text-[13px] text-mist-300">从左侧选择一个版本查看完整指令、评分标准与示例。</Card>
          ) : detail.isLoading ? <Skeleton className="h-48" /> : detail.isError ? (
            <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
          ) : detail.data ? (
            <Card className="p-4">
              <div className="flex items-start justify-between gap-2">
                <div><p className="text-[14px] text-mist-100">{detail.data.title}</p><p className="mt-0.5 font-mono text-[11px] text-fg-muted">{detail.data.skill_key} · v{detail.data.version}</p></div>
                <button className="text-[12px] text-fg-muted hover:text-mist-200" onClick={() => setSelected(null)}>关闭</button>
              </div>
              <ContractBlock title="指令" value={detail.data.instruction} />
              <ContractBlock title="评分标准" value={JSON.stringify(detail.data.rubric, null, 2)} mono />
              <ContractBlock title={`示例（${detail.data.examples.length}）`} value={JSON.stringify(detail.data.examples, null, 2)} mono />
              <p className="mt-3 break-all font-mono text-[10.5px] text-fg-muted">sha256 {detail.data.content_sha256}</p>
            </Card>
          ) : null}
        </section>
      </div>
    </div>
  )
}

function ContractBlock({ title, value, mono }: { title: string; value: string; mono?: boolean }) {
  return (
    <div className="mt-3">
      <p className="text-[11px] uppercase tracking-wider text-fg-muted">{title}</p>
      <pre className={cx('mt-1 max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-ink-950/60 p-2.5 text-[12px] text-mist-300', mono && 'font-mono text-[11px]')}>{value}</pre>
    </div>
  )
}

function SkillBindings({ ws, isAdmin }: { ws: string; isAdmin: boolean }) {
  const qc = useQueryClient()
  const [offset, setOffset] = useState(0)
  const [agentKey, setAgentKey] = useState('')
  const [skillId, setSkillId] = useState('')
  const [error, setError] = useState<string | null>(null)
  const agents = useQuery({ queryKey: ['agents', ws], queryFn: () => request<Page<AgentCard>>(`/api/v1/workspaces/${ws}/agents`) })
  const skills = useQuery({
    queryKey: ['agent-skills', ws, 'all'],
    queryFn: () => request<Page<AgentSkill>>(`/api/v1/workspaces/${ws}/agent-skills`, { params: { limit: 100 } }),
  })
  const bindings = useQuery({
    queryKey: ['agent-skill-bindings', ws, offset],
    queryFn: () => request<Page<AgentSkillBinding>>(`/api/v1/workspaces/${ws}/agent-skill-bindings`, { params: { limit: PAGE, offset } }),
  })
  const create = useMutation({
    mutationFn: () => request<AgentSkillBinding>(`/api/v1/workspaces/${ws}/agent-skill-bindings`, {
      method: 'POST',
      body: { agent_key: agentKey, skill_id: skillId, enabled: true },
    }),
    onSuccess: () => {
      setError(null)
      setSkillId('')
      void qc.invalidateQueries({ queryKey: ['agent-skill-bindings', ws] })
    },
  })
  const toggle = useMutation({
    mutationFn: (b: AgentSkillBinding) => request<AgentSkillBinding>(`/api/v1/workspaces/${ws}/agent-skill-bindings/${b.id}`, {
      method: 'PATCH',
      body: { enabled: !b.enabled },
    }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['agent-skill-bindings', ws] }),
  })

  const submit = () => {
    setError(null)
    if (!agentKey || !skillId) {
      setError('请选择智能体与技能版本')
      return
    }
    create.mutate()
  }

  return (
    <div className="space-y-3">
      {isAdmin ? (
        <Card className="p-4">
          <div className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
            <Field label="智能体">
              <select className={inputClass} value={agentKey} onChange={(e) => setAgentKey(e.target.value)}>
                <option value="">选择智能体</option>
                {(agents.data?.items ?? []).map((a) => <option key={a.agent_key} value={a.agent_key}>{a.name}</option>)}
              </select>
            </Field>
            <Field label="技能版本" hint="只允许输出结构与智能体任务类型兼容的版本；重复绑定返回 409。">
              <select className={inputClass} value={skillId} onChange={(e) => setSkillId(e.target.value)}>
                <option value="">选择技能版本</option>
                {(skills.data?.items ?? []).map((s) => <option key={s.id} value={s.id}>{s.title} · {skillLabel(s.skill_key)} v{s.version}（{OUTPUT_LABELS[s.output_schema_name] ?? s.output_schema_name}）</option>)}
              </select>
            </Field>
            <Button size="sm" loading={create.isPending} onClick={submit}>启用绑定</Button>
          </div>
          {error || create.isError ? <p className="mt-2 text-[12px] text-ember-400">{error ?? (create.error instanceof Error ? create.error.message : '绑定失败')}</p> : null}
          {create.isSuccess ? <p className="mt-2 text-[12px] text-moss-400">已绑定 {agentLabel(create.data.agent_key)} · {skillLabel(create.data.skill_key)} v{create.data.skill_version}。新任务与后续评测会按新的版本指纹登记。</p> : null}
        </Card>
      ) : <p className="text-[12px] text-fg-muted">只读：创建或启停绑定需要管理员权限。</p>}

      {bindings.isLoading ? <Skeleton className="h-48" /> : bindings.isError ? (
        <ErrorState error={bindings.error} onRetry={() => void bindings.refetch()} />
      ) : (bindings.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="还没有技能绑定" body="未绑定的技能不会进入智能体上下文。绑定本身也不会授权工具或审批。" />
      ) : (
        <div className="overflow-hidden rounded-xl border border-ink-700">
          <table className="w-full text-left text-[12.5px]">
            <thead className="bg-ink-900/80 text-[11px] text-fg-muted"><tr><th className="px-3 py-2">智能体</th><th className="px-3 py-2">技能</th><th className="px-3 py-2">状态</th><th className="px-3 py-2">更新时间</th><th className="px-3 py-2" /></tr></thead>
            <tbody className="divide-y divide-ink-800">
              {bindings.data?.items.map((b) => (
                <tr key={b.id} className="bg-ink-900/30">
                  <td className="px-3 py-2.5 text-mist-100">{agentLabel(b.agent_key)}</td>
                  <td className="px-3 py-2.5"><span className="text-mist-200">{skillLabel(b.skill_key)}</span><span className="ml-1 font-mono text-[11px] text-fg-muted">v{b.skill_version}</span></td>
                  <td className="px-3 py-2.5"><span className={cx('text-[11.5px]', b.enabled ? 'text-moss-400' : 'text-fg-muted')}>{b.enabled ? '已启用' : '已停用'}</span></td>
                  <td className="px-3 py-2.5 text-fg-muted">{formatTime(b.updated_at)}</td>
                  <td className="px-3 py-2.5 text-right">
                    {isAdmin ? <Button size="sm" variant="ghost" loading={toggle.isPending && toggle.variables?.id === b.id} onClick={() => toggle.mutate(b)}>{b.enabled ? '停用' : '启用'}</Button> : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {toggle.isError ? <p className="text-[12px] text-ember-400">切换失败：{toggle.error instanceof Error ? toggle.error.message : '未知错误'}</p> : null}
      <Pager total={bindings.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
    </div>
  )
}
