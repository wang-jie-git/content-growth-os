import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, ErrorState, Field, Skeleton, formatTime, inputClass } from '../../components/ui/primitives'
import { request, type AgentCard, type AgentEvaluation, type Page } from '../../lib/api-client'
import {
  budgetBody,
  budgetForm,
  budgetSummary,
  type AiBudget,
} from '../../lib/ai-budget'
import {
  agentTierBody,
  routingBody,
  routingForm,
  routingSummary,
  type AiRouting,
} from '../../lib/ai-routing'
import {
  regressionGateBody,
  regressionGateForm,
  regressionGateStatusLabel,
  regressionGateSummary,
  type AiRegressionGate,
} from '../../lib/ai-regression-gate'
import { useAuth } from '../../lib/auth'
import {
  providerConnectionBody,
  type AiProviderConnection,
} from '../../lib/ai-routing'

export function AiSettings({ ws }: { ws: string }) {
  const qc = useQueryClient()
  const { workspace } = useAuth()
  const canEdit = workspace?.role === 'owner' || workspace?.role === 'admin'
  const routing = useQuery({
    queryKey: ['ai-routing', ws],
    queryFn: () => request<AiRouting>(`/api/v1/workspaces/${ws}/ai-settings/routing`),
  })
  const agents = useQuery({
    queryKey: ['routing-agents', ws],
    queryFn: () => request<Page<AgentCard>>(`/api/v1/workspaces/${ws}/agents`),
  })
  const budget = useQuery({
    queryKey: ['ai-budget', ws],
    queryFn: () => request<AiBudget>(`/api/v1/workspaces/${ws}/ai-settings/budget`),
  })
  const gate = useQuery({
    queryKey: ['ai-regression-gate', ws],
    queryFn: () => request<AiRegressionGate>(`/api/v1/workspaces/${ws}/ai-settings/regression-gate`),
  })
  const providerConnection = useQuery({
    queryKey: ['ai-provider-connection', ws],
    queryFn: () => request<AiProviderConnection>(`/api/v1/workspaces/${ws}/ai-settings/provider-connection`),
  })
  const evals = useQuery({
    queryKey: ['agent-evals', ws, 'settings'],
    queryFn: () => request<Page<AgentEvaluation>>(`/api/v1/workspaces/${ws}/agent-evaluations`, {
      params: { limit: 100, status: 'succeeded' },
    }),
  })
  const [draft, setDraft] = useState<ReturnType<typeof routingForm>>(routingForm(undefined))
  const [loadedRevision, setLoadedRevision] = useState<string | null>(null)
  const serverRevision = routing.data ? JSON.stringify(routingForm(routing.data)) : null
  // Server data is the source of truth. Reset the draft when a fetch brings a different
  // stored configuration (e.g. another admin saved it), not on every unrelated render.
  if (serverRevision && serverRevision !== loadedRevision) {
    setLoadedRevision(serverRevision)
    setDraft(routingForm(routing.data))
  }
  const { models, maxTokens, timeoutSeconds, providerMode, agentTiers } = draft
  const [budgetDraft, setBudgetDraft] = useState<ReturnType<typeof budgetForm>>(budgetForm(undefined))
  const [budgetRevision, setBudgetRevision] = useState<string | null>(null)
  const budgetServerRevision = budget.data ? JSON.stringify(budgetForm(budget.data)) : null
  if (budgetServerRevision && budgetServerRevision !== budgetRevision) {
    setBudgetRevision(budgetServerRevision)
    setBudgetDraft(budgetForm(budget.data))
  }
  const [gateDraft, setGateDraft] = useState<ReturnType<typeof regressionGateForm>>(
    regressionGateForm(undefined),
  )
  const [gateRevision, setGateRevision] = useState<string | null>(null)
  const gateServerRevision = gate.data ? JSON.stringify(regressionGateForm(gate.data)) : null
  if (gateServerRevision && gateServerRevision !== gateRevision) {
    setGateRevision(gateServerRevision)
    setGateDraft(regressionGateForm(gate.data))
  }
  const [providerDraft, setProviderDraft] = useState({
    baseUrl: '',
    apiKey: '',
    defaultModel: '',
    fastModel: '',
    enabled: false,
  })
  const [providerRevision, setProviderRevision] = useState<string | null>(null)
  const providerServerRevision = providerConnection.data
    ? JSON.stringify([providerConnection.data.base_url, providerConnection.data.default_model, providerConnection.data.fast_model, providerConnection.data.enabled])
    : null
  if (providerServerRevision && providerServerRevision !== providerRevision) {
    setProviderRevision(providerServerRevision)
    setProviderDraft({
      baseUrl: providerConnection.data?.base_url ?? '',
      apiKey: '',
      defaultModel: providerConnection.data?.default_model ?? '',
      fastModel: providerConnection.data?.fast_model ?? '',
      enabled: providerConnection.data?.enabled ?? false,
    })
  }

  const save = useMutation({
    mutationFn: () =>
      request<AiRouting>(`/api/v1/workspaces/${ws}/ai-settings/routing`, {
        method: 'PUT',
        body: routingBody(models, maxTokens, timeoutSeconds, providerMode, agentTierBody(agentTiers)),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-routing', ws] })
    },
  })
  const saveGate = useMutation({
    mutationFn: () =>
      request<AiRegressionGate>(`/api/v1/workspaces/${ws}/ai-settings/regression-gate`, {
        method: 'PUT',
        body: regressionGateBody(gateDraft),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-regression-gate', ws] })
    },
  })
  const saveProviderConnection = useMutation({
    mutationFn: () =>
      request<AiProviderConnection>(`/api/v1/workspaces/${ws}/ai-settings/provider-connection`, {
        method: 'PUT',
        body: providerConnectionBody(providerDraft),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-provider-connection', ws] })
      void qc.invalidateQueries({ queryKey: ['ai-routing', ws] })
    },
  })
  const deleteProviderConnection = useMutation({
    mutationFn: () =>
      request<AiProviderConnection>(`/api/v1/workspaces/${ws}/ai-settings/provider-connection`, {
        method: 'DELETE',
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-provider-connection', ws] })
      void qc.invalidateQueries({ queryKey: ['ai-routing', ws] })
    },
  })
  const saveBudget = useMutation({
    mutationFn: () =>
      request<AiBudget>(`/api/v1/workspaces/${ws}/ai-settings/budget`, {
        method: 'PUT',
        body: budgetBody(
          budgetDraft.enabled,
          budgetDraft.periodDays,
          budgetDraft.maxTokens,
          budgetDraft.maxCostUsd,
        ),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-budget', ws] })
    },
  })

  if (routing.isLoading || budget.isLoading || gate.isLoading || providerConnection.isLoading) return <Skeleton className="h-40" />
  if (routing.isError) return <ErrorState error={routing.error} onRetry={() => void routing.refetch()} />
  if (budget.isError) return <ErrorState error={budget.error} onRetry={() => void budget.refetch()} />
  if (gate.isError) return <ErrorState error={gate.error} onRetry={() => void gate.refetch()} />
  if (providerConnection.isError) return <ErrorState error={providerConnection.error} onRetry={() => void providerConnection.refetch()} />
  if (!routing.data || !budget.data || !gate.data || !providerConnection.data) return null
  const data = routing.data

  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-display text-lg text-mist-100">工作区模型路由</h2>
            <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              工作区可选择部署 Provider，也可启用自己的 OpenAI-compatible 连接；密钥永不回显，仅显示是否已配置。
            </p>
          </div>
          <span className="shrink-0 rounded-full border border-ink-700 px-2.5 py-1 text-[11.5px] text-mist-300">
            {data.provider.provider} · {data.provider.has_api_key ? '密钥已配置' : '密钥未配置'}
          </span>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Field label="默认模型" hint={`继承值：${data.inherited_models.default}`}>
            <input
              className={inputClass}
              value={models.default}
              onChange={(e) => setDraft({ ...draft, models: { ...models, default: e.target.value } })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="快速模型" hint={`继承值：${data.inherited_models.fast}`}>
            <input
              className={inputClass}
              value={models.fast}
              onChange={(e) => setDraft({ ...draft, models: { ...models, fast: e.target.value } })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="单次 max_tokens" hint={`留空继承部署上限 ${data.limits.max_tokens}`}>
            <input
              className={inputClass}
              inputMode="numeric"
              value={maxTokens}
              onChange={(e) => setDraft({ ...draft, maxTokens: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="单次超时（秒）" hint={`留空继承部署上限 ${data.limits.timeout_seconds}`}>
            <input
              className={inputClass}
              inputMode="decimal"
              value={timeoutSeconds}
              onChange={(e) => setDraft({ ...draft, timeoutSeconds: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
        </div>

        <div className="mt-4">
          <Field label="执行模式" hint="mock 只用于测试/演示，其输出不代表真实模型生成">
            <select
              className={inputClass}
              value={providerMode}
              onChange={(e) => setDraft({ ...draft, providerMode: e.target.value as 'deployment' | 'mock' })}
              disabled={!canEdit}
            >
              <option value="deployment">部署 provider（真实接入）</option>
              <option value="mock">mock（测试/演示）</option>
            </select>
          </Field>
        </div>

        <div className="mt-4 flex items-center gap-3">
          <Button onClick={() => save.mutate()} disabled={!canEdit} loading={save.isPending}>
            保存路由
          </Button>
          {!canEdit ? <span className="text-[12px] text-fg-muted">只有 owner/admin 可修改</span> : null}
          {save.isSuccess ? <span className="text-[12.5px] text-moss-400">已保存，后续 AI 任务将使用新路由</span> : null}
          {save.isError ? <span className="text-[12.5px] text-ember-400">{(save.error as Error).message}</span> : null}
        </div>
      </Card>

      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="font-display text-[15px] text-mist-100">工作区自建 Provider</h3>
            <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              仅 OpenAI-compatible；生产需 https 与部署白名单。密钥加密存储、不回显；留空表示保留旧密钥。启用后该工作区任务使用自建连接，失败不切部署备用端点。
            </p>
          </div>
          <span className="shrink-0 rounded-full border border-ink-700 px-2.5 py-1 text-[11.5px] text-mist-300">
            {providerConnection.data.source === 'workspace' ? '工作区连接' : '部署连接'}
          </span>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Field label="Base URL" hint="例如 https://llm.example.com/v1">
            <input
              className={inputClass}
              value={providerDraft.baseUrl}
              onChange={(e) => setProviderDraft({ ...providerDraft, baseUrl: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="API key" hint="为空表示保留旧 key；保存后不会回显">
            <input
              className={inputClass}
              type="password"
              autoComplete="off"
              value={providerDraft.apiKey}
              onChange={(e) => setProviderDraft({ ...providerDraft, apiKey: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="默认模型">
            <input
              className={inputClass}
              value={providerDraft.defaultModel}
              onChange={(e) => setProviderDraft({ ...providerDraft, defaultModel: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="快速模型">
            <input
              className={inputClass}
              value={providerDraft.fastModel}
              onChange={(e) => setProviderDraft({ ...providerDraft, fastModel: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Field label="启用工作区连接">
            <select
              className={inputClass}
              value={providerDraft.enabled ? 'true' : 'false'}
              onChange={(e) => setProviderDraft({ ...providerDraft, enabled: e.target.value === 'true' })}
              disabled={!canEdit}
            >
              <option value="false">关闭（使用部署连接）</option>
              <option value="true">启用（本工作区任务使用自建连接）</option>
            </select>
          </Field>
          <div className="flex items-end gap-3">
            <Button onClick={() => saveProviderConnection.mutate()} disabled={!canEdit || saveProviderConnection.isPending} loading={saveProviderConnection.isPending}>
              保存 Provider
            </Button>
            {providerConnection.data.source === 'workspace' ? (
              <Button variant="ghost" onClick={() => deleteProviderConnection.mutate()} disabled={!canEdit || deleteProviderConnection.isPending}>
                删除
              </Button>
            ) : null}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[12.5px]">
          <span className="text-fg-muted">{providerConnection.data.has_api_key ? '密钥已配置' : '密钥未配置'}</span>
          {saveProviderConnection.isSuccess ? <span className="text-moss-400">已保存，后续本工作区 AI 任务使用新连接</span> : null}
          {saveProviderConnection.isError ? <span className="text-ember-400">{(saveProviderConnection.error as Error).message}</span> : null}
          {deleteProviderConnection.isError ? <span className="text-ember-400">{(deleteProviderConnection.error as Error).message}</span> : null}
        </div>
      </Card>

      <Card className="p-5">
        <h3 className="font-display text-[15px] text-mist-100">按 Agent 覆盖模型</h3>
        <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
          日常运营默认使用工作区默认模型；可把单个 Agent 切到快速模型。任务显式指定的层级优先；自建 Provider 启用后仅影响本工作区且不走部署 fallback。
        </p>
        {agents.isLoading ? (
          <Skeleton className="mt-4 h-24" />
        ) : agents.isError ? (
          <ErrorState error={agents.error} onRetry={() => void agents.refetch()} />
        ) : (
          <div className="mt-4 overflow-hidden rounded-lg border border-ink-700">
            <table className="w-full text-left text-[12.5px]">
              <thead className="bg-ink-900/80 text-[11px] uppercase tracking-wider text-fg-muted">
                <tr>
                  <th className="px-3 py-2.5">Agent</th>
                  <th className="px-3 py-2.5">模型层级</th>
                  <th className="px-3 py-2.5">实际模型</th>
                  <th className="px-3 py-2.5">来源</th>
                  <th className="px-3 py-2.5">单次上限</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800">
                {agents.data?.items.map((agent) => {
                  return (
                    <tr key={agent.agent_key} className="bg-ink-900/30">
                      <td className="px-3 py-2.5">
                        <span className="text-mist-200">{agent.name}</span>
                        <span className="ml-2 font-mono text-[11px] text-fg-muted">{agent.agent_key}</span>
                      </td>
                      <td className="px-3 py-2.5">
                        <select
                          aria-label={`${agent.name} 模型层级`}
                          className="rounded border border-ink-700 bg-ink-900 px-2 py-1 text-mist-200"
                          value={agentTiers[agent.agent_key] ?? ''}
                          onChange={(e) =>
                            setDraft({
                              ...draft,
                              agentTiers: {
                                ...agentTiers,
                                [agent.agent_key]: e.target.value as '' | 'default' | 'fast',
                              },
                            })
                          }
                          disabled={!canEdit}
                        >
                          <option value="">继承（默认）</option>
                          <option value="default">默认模型</option>
                          <option value="fast">快速模型</option>
                        </select>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11.5px] text-mist-300">
                        {agentTiers[agent.agent_key] === 'fast'
                          ? models.fast || data.inherited_models.fast
                          : models.default || data.inherited_models.default}
                      </td>
                      <td className="px-3 py-2.5 text-mist-300">
                        {agentTiers[agent.agent_key]
                          ? 'Agent 覆盖'
                          : '工作区默认'}
                      </td>
                      <td className="px-3 py-2.5 text-mist-300">
                        {Math.min(data.max_tokens, agent.default_max_tokens)} tokens / {Math.min(data.timeout_seconds, agent.default_timeout_seconds)}s
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="font-display text-[15px] text-mist-100">预算闸门</h3>
            <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              按工作区统计真实用量并预留下一次调用的 token 上限。成本是估算，不是账单；未计价模型在成本预算下会拒绝任务，不会按 $0 处理。预算拦截不是自动降级。
            </p>
          </div>
          <span className="shrink-0 rounded-full border border-ink-700 px-2.5 py-1 text-[11.5px] text-mist-300">
            {budgetSummary(budget.data)}
          </span>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Field label="启用预算闸门">
            <select
              aria-label="启用预算闸门"
              className={inputClass}
              value={budgetDraft.enabled ? 'true' : 'false'}
              onChange={(e) => setBudgetDraft({ ...budgetDraft, enabled: e.target.value === 'true' })}
              disabled={!canEdit}
            >
              <option value="false">关闭</option>
              <option value="true">启用</option>
            </select>
          </Field>
          <Field label="统计周期（天）" hint="1–365 天，默认 30 天">
            <input
              className={inputClass}
              inputMode="numeric"
              value={budgetDraft.periodDays}
              onChange={(e) => setBudgetDraft({ ...budgetDraft, periodDays: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="最大 token" hint="留空表示不按 token 限制；启用时至少配置一项">
            <input
              className={inputClass}
              inputMode="numeric"
              value={budgetDraft.maxTokens}
              onChange={(e) => setBudgetDraft({ ...budgetDraft, maxTokens: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
          <Field label="最大估算成本（USD）" hint="需部署配置精确模型价格；未计价会失败关闭">
            <input
              className={inputClass}
              inputMode="decimal"
              value={budgetDraft.maxCostUsd}
              onChange={(e) => setBudgetDraft({ ...budgetDraft, maxCostUsd: e.target.value })}
              disabled={!canEdit}
            />
          </Field>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button
            onClick={() => saveBudget.mutate()}
            disabled={!canEdit || saveBudget.isPending || !budgetDraft.enabled}
          >
            {saveBudget.isPending ? '保存中…' : '保存预算'}
          </Button>
          {!canEdit ? <span className="text-[12px] text-fg-muted">只有 owner/admin 可修改</span> : null}
          {budgetDraft.enabled && budgetDraft.maxTokens.trim() === '' && budgetDraft.maxCostUsd.trim() === '' ? (
            <span className="text-[12px] text-ember-400">启用时至少填写 token 或成本限额</span>
          ) : null}
          {saveBudget.isSuccess ? <span className="text-[12.5px] text-moss-400">已保存，预算闸门将拦截新任务</span> : null}
          {saveBudget.isError ? <span className="text-[12.5px] text-ember-400">{(saveBudget.error as Error).message}</span> : null}
        </div>
      </Card>

      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="font-display text-[15px] text-mist-100">自动回归拦截</h3>
            <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              复用离线回归比较证据，只在启用 Skill 绑定时做保守拦截：regressed 或证据不可核实会拒绝启用。
              它不拦截内容任务、不自动回滚、不自动晋升、不部署，也不是线上质量评价。
            </p>
          </div>
          <span className="shrink-0 rounded-full border border-ink-700 px-2.5 py-1 text-[11.5px] text-mist-300">
            {regressionGateSummary(gate.data)}
          </span>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Field label="启用自动回归拦截">
            <select
              aria-label="启用自动回归拦截"
              className={inputClass}
              value={gateDraft.enabled ? 'true' : 'false'}
              onChange={(e) => setGateDraft({ ...gateDraft, enabled: e.target.value === 'true' })}
              disabled={!canEdit}
            >
              <option value="false">关闭</option>
              <option value="true">启用</option>
            </select>
          </Field>
          <Field label="适用 Agent" hint={evals.isError ? '评测列表加载失败，请稍后重试' : '留空表示所有 Agent；只影响 Skill 绑定启用'}>
            <select
              aria-label="适用 Agent"
              className={inputClass}
              value={gateDraft.agent_key ?? ''}
              onChange={(e) => {
                const agentKey = e.target.value || null
                setGateDraft({
                  ...gateDraft,
                  agent_key: agentKey,
                  baseline_evaluation_id: null,
                  candidate_evaluation_id: null,
                })
              }}
              disabled={!canEdit}
            >
              <option value="">所有 Agent</option>
              {(agents.data?.items ?? []).map((agent) => (
                <option key={agent.agent_key} value={agent.agent_key}>
                  {agent.name} ({agent.agent_key})
                </option>
              ))}
            </select>
          </Field>
          <Field label="基线评测 ID" hint="同一 Agent、同一任务类型与同一套件的已完成评测">
            <select
              className={inputClass}
              value={gateDraft.baseline_evaluation_id ?? ''}
              onChange={(e) =>
                setGateDraft({ ...gateDraft, baseline_evaluation_id: e.target.value || null })
              }
              disabled={!canEdit}
            >
              <option value="">请选择评测</option>
              {(evals.data?.items ?? [])
                .filter((item) => !gateDraft.agent_key || item.agent_key === gateDraft.agent_key)
                .map((item) => (
                <option key={item.id} value={item.id}>
                  {formatTime(item.created_at)} · {item.agent_key} · {item.suite_key} · {item.passed_count}/{item.case_count} · {item.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="对照评测 ID" hint="与基线口径一致；启用时基线和对照不能相同">
            <select
              className={inputClass}
              value={gateDraft.candidate_evaluation_id ?? ''}
              onChange={(e) =>
                setGateDraft({ ...gateDraft, candidate_evaluation_id: e.target.value || null })
              }
              disabled={!canEdit}
            >
              <option value="">请选择评测</option>
              {(evals.data?.items ?? [])
                .filter((item) => !gateDraft.agent_key || item.agent_key === gateDraft.agent_key)
                .map((item) => (
                <option key={item.id} value={item.id}>
                  {formatTime(item.created_at)} · {item.agent_key} · {item.suite_key} · {item.passed_count}/{item.case_count} · {item.id.slice(0, 8)}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="mt-3 grid gap-2 text-[12.5px] md:grid-cols-3">
          <div className="flex justify-between border-b border-ink-800 pb-1.5">
            <dt className="text-fg-muted">上次比较</dt>
            <dd className="text-mist-200">
              {gate.data.last_status ? regressionGateStatusLabel(gate.data.last_status) : '—'}
            </dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-1.5">
            <dt className="text-fg-muted">基线版本</dt>
            <dd className="max-w-[60%] truncate font-mono text-mist-200" title={gate.data.baseline_version_id ?? ''}>
              {gate.data.baseline_version_id ?? '—'}
            </dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-1.5">
            <dt className="text-fg-muted">对照版本</dt>
            <dd className="max-w-[60%] truncate font-mono text-mist-200" title={gate.data.candidate_version_id ?? ''}>
              {gate.data.candidate_version_id ?? '—'}
            </dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-1.5 md:col-span-3">
            <dt className="text-fg-muted">不可比较原因</dt>
            <dd className="text-mist-200">{gate.data.last_reason ?? '—'}</dd>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button
            onClick={() => saveGate.mutate()}
            disabled={!canEdit || saveGate.isPending || (gateDraft.enabled && (!gateDraft.baseline_evaluation_id || !gateDraft.candidate_evaluation_id))}
          >
            {saveGate.isPending ? '保存中…' : '保存回归拦截'}
          </Button>
          {!canEdit ? <span className="text-[12px] text-fg-muted">只有 owner/admin 可修改</span> : null}
          {gateDraft.enabled && (!gateDraft.baseline_evaluation_id || !gateDraft.candidate_evaluation_id) ? (
            <span className="text-[12px] text-ember-400">启用时必须填写基线与对照评测 ID</span>
          ) : null}
          {saveGate.isSuccess ? <span className="text-[12.5px] text-moss-400">已保存，新启用的匹配 Skill 绑定将受拦截</span> : null}
          {saveGate.isError ? <span className="text-[12.5px] text-ember-400">{(saveGate.error as Error).message}</span> : null}
        </div>
      </Card>

      <Card className="p-5">
        <h3 className="font-display text-[15px] text-mist-100">当前生效</h3>
        <p className="mt-2 font-mono text-[12px] leading-relaxed text-mist-300">{routingSummary(data)}</p>
        <dl className="mt-3 grid gap-2 text-[12.5px] md:grid-cols-2">
          <div className="flex justify-between border-b border-ink-800 pb-1.5">
            <dt className="text-fg-muted">Provider 地址</dt>
            <dd className="max-w-[60%] truncate font-mono text-mist-200" title={data.provider.base_url}>
              {data.provider.base_url}
            </dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-1.5">
            <dt className="text-fg-muted">部署模式</dt>
            <dd className="text-mist-200">{data.provider.deployment_mode}</dd>
          </div>
        </dl>
      </Card>
    </div>
  )
}
