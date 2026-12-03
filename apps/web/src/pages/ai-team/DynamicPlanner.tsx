import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, StatusPill, inputClass } from '../../components/ui/primitives'
import { request, type Page } from '../../lib/api-client'
import { useAuth } from '../../lib/auth'
import { agentLabel, taskTypeLabel } from '../../lib/labels'
import {
  DYNAMIC_MODES,
  canCreateStandalone,
  dynamicFactLabel,
  dynamicNodeBody,
  dynamicProposalBody,
  proposalError,
  type DynamicDraft,
  type DynamicMode,
  type DynamicProposal,
  type DynamicStep,
} from '../../lib/director'
import type { Project } from '../../lib/project-types'

const PREFLIGHT_LABELS: Record<string, string> = {
  ready: '前置就绪',
  blocked: '前置阻塞',
}

export function DynamicPlanner({ ws }: { ws: string }) {
  const { workspace } = useAuth()
  const qc = useQueryClient()
  const canWrite = Boolean(workspace && workspace.role !== 'viewer')
  const [projectId, setProjectId] = useState('')
  const [mode, setMode] = useState<DynamicMode>('auto')
  const [objective, setObjective] = useState('按当前项目状态推进下一步可审阅的工作')
  const [includeResearch, setIncludeResearch] = useState(true)
  const [created, setCreated] = useState<DynamicProposal | null>(null)
  const projects = useQuery({
    queryKey: ['projects', ws],
    queryFn: () => request<Page<Project>>(`/api/v1/workspaces/${ws}/projects?limit=100`),
  })
  const visibleProjectId =
    projectId && (projects.data?.items ?? []).some((p) => p.id === projectId && p.status !== 'archived')
      ? projectId
      : (projects.data?.items.find((p) => p.status !== 'archived')?.id ?? '')
  const draft = useQuery({
    queryKey: ['dynamic-draft', ws, visibleProjectId, mode],
    queryFn: () =>
      request<DynamicDraft>(`/api/v1/workspaces/${ws}/director/dynamic-drafts`, {
        method: 'POST',
        body: { project_id: visibleProjectId, mode },
      }),
    enabled: Boolean(visibleProjectId),
    retry: false,
  })

  const onCreated = (proposal: DynamicProposal) => {
    setCreated(proposal)
    void qc.invalidateQueries({ queryKey: ['director-plans', ws] })
    void qc.invalidateQueries({ queryKey: ['director-pendingApprovals', ws] })
  }
  const createProposal = useMutation({
    mutationFn: () =>
      request<DynamicProposal>(`/api/v1/workspaces/${ws}/director/dynamic-proposals`, {
        method: 'POST',
        body: dynamicProposalBody(visibleProjectId, draft.data?.draft_id ?? '', objective, mode, includeResearch),
      }),
    onSuccess: onCreated,
  })
  const createNode = useMutation({
    mutationFn: (step: DynamicStep) =>
      request<DynamicProposal>(`/api/v1/workspaces/${ws}/director/dynamic-nodes`, {
        method: 'POST',
        body: dynamicNodeBody(
          visibleProjectId,
          draft.data?.draft_id ?? '',
          step.key,
          objective,
          mode,
          includeResearch,
        ),
      }),
    onSuccess: onCreated,
  })
  const createError = createProposal.error ?? createNode.error
  const canSubmit = Boolean(canWrite && visibleProjectId && draft.data && objective.trim().length >= 3)

  return (
    <div className="space-y-5">
      <Card className="border-gold-400/25 bg-gold-400/5 p-4 text-[12.5px] leading-relaxed text-mist-300">
        <span className="font-medium text-gold-400">有界动态规划，不是无限自主循环。</span>{' '}
        草案只依据当前项目数据编排 2–5 个已登记的只读步骤；生成草案不调用模型、不创建任务。无论整体计划还是单步计划，都必须人工批准后才会执行。
      </Card>

      <Card className="p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-[17px] text-mist-100">动态草案</h2>
            <p className="mt-1 text-[12px] text-fg-muted">规则规划会随项目状态刷新；状态变化后旧草案会被服务端拒绝。</p>
          </div>
          <Button
            size="sm"
            variant="outline"
            disabled={!visibleProjectId}
            loading={draft.isFetching}
            onClick={() => void draft.refetch()}
          >
            重新生成草案
          </Button>
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          <Field label="项目" hint={projects.isError ? '项目列表加载失败' : undefined}>
            <select className={inputClass} value={visibleProjectId} onChange={(e) => setProjectId(e.target.value)}>
              {!visibleProjectId ? <option value="">暂无可选项目</option> : null}
              {(projects.data?.items ?? [])
                .filter((p) => p.status !== 'archived')
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
            </select>
          </Field>
          <Field label="规划重点">
            <select
              className={inputClass}
              value={mode}
              onChange={(e) => {
                setMode(e.target.value as DynamicMode)
                setCreated(null)
              }}
            >
              {DYNAMIC_MODES.map((m) => (
                <option key={m.key} value={m.key}>
                  {m.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="目标说明">
            <input
              className={inputClass}
              value={objective}
              maxLength={2000}
              onChange={(e) => setObjective(e.target.value)}
            />
          </Field>
        </div>
        <label className="mt-3 flex items-center gap-2 text-[12px] text-mist-300">
          <input type="checkbox" checked={includeResearch} onChange={(e) => setIncludeResearch(e.target.checked)} />
          整体计划包含研究步骤（不会伪造检索来源；工具不可用时明确标记）
        </label>
      </Card>

      {!visibleProjectId ? (
        <EmptyState title="没有可规划的项目" body="先创建并激活一个项目，再生成动态草案。" />
      ) : draft.isLoading ? (
        <Skeleton className="h-64" />
      ) : draft.isError ? (
        <Card className="p-4">
          <ErrorState error={draft.error} onRetry={() => void draft.refetch()} />
          <p className="mt-2 text-[12px] text-fg-muted">
            草案不可用时会直接报错，不会退回固定工作流或伪造步骤。
          </p>
        </Card>
      ) : draft.data ? (
        <>
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-display text-[16px] text-mist-100">为什么是这些步骤</h3>
              <div className="flex items-center gap-2">
                <StatusPill
                  status={draft.data.preflight}
                  label={PREFLIGHT_LABELS[draft.data.preflight] ?? draft.data.preflight}
                />
                <span className="font-mono text-[11px] text-fg-muted">草案 {draft.data.draft_id.slice(0, 12)}</span>
              </div>
            </div>
            <p className="mt-2 text-[12.5px] leading-relaxed text-mist-300">{draft.data.rationale}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {Object.entries(draft.data.facts)
                .filter(([key]) => key !== 'project_id')
                .map(([key, value]) => {
                  const fact = dynamicFactLabel(key, value)
                  return (
                    <span key={key} className="rounded-md border border-ink-700 bg-ink-900/40 px-2 py-1 text-[11.5px] text-mist-300">
                      {fact.label}：{fact.value}
                    </span>
                  )
                })}
            </div>
            {draft.data.warnings.length > 0 ? (
              <ul className="mt-3 space-y-1 text-[12px] text-gold-400">
                {draft.data.warnings.map((warning) => (
                  <li key={warning}>· {warning}</li>
                ))}
              </ul>
            ) : null}
          </Card>

          <div className="space-y-2">
            {draft.data.steps.map((step, index) => {
              const standalone = canCreateStandalone(step, includeResearch)
              return (
                <Card key={step.key} className="p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] text-fg-muted">步骤 {index + 1}</span>
                        <p className="text-[13.5px] text-mist-100">{step.label}</p>
                        <StatusPill
                          status={step.preflight}
                          label={PREFLIGHT_LABELS[step.preflight] ?? step.preflight}
                        />
                      </div>
                      <p className="mt-1 text-[12.5px] text-mist-300">{step.purpose}</p>
                      <p className="mt-1 font-mono text-[11px] text-fg-muted">
                        {agentLabel(step.agent_key)} · {taskTypeLabel(step.task_type)}
                        {step.depends_on.length ? ` · 依赖 ${step.depends_on.join('、')}` : ' · 无上游依赖'}
                      </p>
                      {step.missing_tools.length > 0 ? (
                        <p className="mt-1 text-[11.5px] text-ember-400">不可用工具：{step.missing_tools.join('、')}</p>
                      ) : null}
                    </div>
                    {canWrite ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={
                          !standalone ||
                          !canSubmit ||
                          step.preflight !== 'ready' ||
                          (!includeResearch && step.depends_on.includes('research'))
                        }
                        loading={createNode.isPending}
                        onClick={() => createNode.mutate(step)}
                      >
                        仅为该步骤创建计划
                      </Button>
                    ) : null}
                  </div>
                  {!standalone ? (
                    <p className="mt-2 text-[11.5px] text-fg-muted">
                      该步骤依赖上游草案产出，需创建整体计划；单独创建不会伪造前置结果。
                    </p>
                  ) : null}
                </Card>
              )
            })}
          </div>

          {canWrite ? (
            <Card className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-[13px] text-mist-100">创建整体草案计划</p>
                  <p className="mt-1 text-[11.5px] text-fg-muted">
                    固定上述步骤与依赖，等待人工批准；不会自动批准或发布。
                  </p>
                  {!includeResearch && draft.data.steps.some((step) => step.key === 'research') ? (
                    <p className="mt-1 text-[11.5px] text-ember-400">
                      为防止草案身份变化，当前草案包含研究步骤，无法取消研究后直接提交；请重新生成草案再提交。
                    </p>
                  ) : null}
                </div>
                <Button
                  disabled={
                    !canSubmit ||
                    draft.data.preflight !== 'ready' ||
                    draft.data.steps.length < 2 ||
                    (!includeResearch && draft.data.steps.some((step) => step.key === 'research'))
                  }
                  loading={createProposal.isPending}
                  onClick={() => createProposal.mutate()}
                >
                  创建待批准计划
                </Button>
              </div>
            </Card>
          ) : (
            <p className="text-[12px] text-fg-muted">只读成员可以查看草案，但没有创建计划的权限。</p>
          )}

          {created ? (
            <Card className="border-gold-400/25 p-4 text-[12px] text-mist-300">
              <p className="text-mist-100">
                已创建待批准计划 · {created.steps.join(' → ')}
              </p>
              <p className="mt-1">
                状态：{created.status === 'awaiting_approval' ? '等待批准（尚未执行）' : created.status} · 模板 SHA{' '}
                <span className="font-mono">{created.workflow_template_sha256.slice(0, 12)}</span>
              </p>
              {created.warnings.length > 0 ? <p className="mt-1 text-gold-400">{created.warnings.join('；')}</p> : null}
            </Card>
          ) : null}
          {createError ? <p className="text-[12px] text-ember-400">创建失败：{proposalError(createError)}</p> : null}
        </>
      ) : null}
    </div>
  )
}
