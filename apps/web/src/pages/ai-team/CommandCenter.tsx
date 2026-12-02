import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  Skeleton,
  StatusPill,
  formatTime,
  inputClass,
} from '../../components/ui/primitives'
import { request, type AiTask, type AiTaskAccepted, type DirectorAction, type DirectorProposal, type Page } from '../../lib/api-client'
import { useAuth } from '../../lib/auth'
import {
  WORKFLOW_H_MISSING_LABELS,
  proposalBody,
  proposalError,
  type DynamicProposal,
  type WorkflowHPreview,
  workflowHActionConfirmationBody,
  workflowHDynamicConfirmationBody,
  workflowHPreviewBody,
} from '../../lib/director'
import type { Content } from '../../lib/content-types'
import { objectiveLabel, type Approval, type Plan, type Project } from '../../lib/project-types'
import { Pager } from './EvaluationCenter'
import { EvidenceChainPanel } from './EvidenceChainPanel'

const PAGE = 10
const PLAN_STATUS_LABELS: Record<string, string> = {
  awaiting_approval: '等待批准',
  running: '执行中',
  succeeded: '已完成',
  failed: '失败',
  cancelled: '已取消',
  paused: '已暂停',
  planning: '规划中',
}

export function CommandCenter({ ws }: { ws: string }) {
  const { workspace } = useAuth()
  const qc = useQueryClient()
  const canWrite = Boolean(workspace && workspace.role !== 'viewer')
  const [action, setAction] = useState('')
  const [projectId, setProjectId] = useState('')
  const [contentId, setContentId] = useState('')
  const [objective, setObjective] = useState('')
  const [autoRevise, setAutoRevise] = useState(false)
  const [instruction, setInstruction] = useState('')
  const [hProjectId, setHProjectId] = useState('')
  const [hContentId, setHContentId] = useState('')
  const [hPreview, setHPreview] = useState<WorkflowHPreview | null>(null)
  const [includeResearch, setIncludeResearch] = useState(true)
  const [runtimeTaskId, setRuntimeTaskId] = useState<string | null>(null)
  const [offset, setOffset] = useState(0)

  const actions = useQuery({
    queryKey: ['director-actions', ws],
    queryFn: () => request<Page<DirectorAction>>(`/api/v1/workspaces/${ws}/director/actions`),
  })
  const selectedAction = actions.data?.items.find((a) => a.key === action)
  const projects = useQuery({
    queryKey: ['projects', ws],
    queryFn: () => request<Page<Project>>(`/api/v1/workspaces/${ws}/projects?limit=100`),
  })
  const visibleProjectId =
    projectId && (projects.data?.items ?? []).some((p) => p.id === projectId && p.status !== 'archived')
      ? projectId
      : (projects.data?.items.find((p) => p.status !== 'archived')?.id ?? '')
  const hProjectIdVisible =
    hProjectId && (projects.data?.items ?? []).some((p) => p.id === hProjectId && p.status !== 'archived')
      ? hProjectId
      : ''
  const hContents = useQuery({
    queryKey: ['contents', ws, hProjectIdVisible, 'workflow-h'],
    queryFn: () => request<Page<Content>>(`/api/v1/workspaces/${ws}/contents`, { params: { project_id: hProjectIdVisible } }),
    enabled: Boolean(hProjectIdVisible),
  })
  const hContentIdVisible =
    hContentId && (hContents.data?.items ?? []).some((content) => content.id === hContentId)
      ? hContentId
      : ''
  const plans = useQuery({
    queryKey: ['director-plans', ws, offset],
    queryFn: () => request<Page<Plan>>(`/api/v1/workspaces/${ws}/director/plans`, { params: { limit: PAGE, offset } }),
  })
  // Director actions that reference a content item need an explicit UUID. Populate a
  // select from the chosen project instead of asking the operator to paste one.
  const contents = useQuery({
    queryKey: ['contents', ws, visibleProjectId],
    queryFn: () => request<Page<Content>>(`/api/v1/workspaces/${ws}/contents`, { params: { project_id: visibleProjectId } }),
    enabled: Boolean(visibleProjectId && selectedAction?.needs_content),
  })
  // Only successful, system-owned runtime checks count as evidence. They prove that a
  // provider call, schema validation and task tracing worked once; they are not a
  // continuous health signal and never prove content quality.
  const runtimeChecks = useQuery({
    queryKey: ['ai-tasks', ws, 'runtime_probe'],
    queryFn: () =>
      request<Page<AiTask>>(`/api/v1/workspaces/${ws}/ai-tasks`, {
        params: { status: 'succeeded', agent_key: 'runtime_probe', task_type: 'runtime_probe', limit: 5 },
      }),
    refetchInterval: 60_000,
  })
  const pendingApprovals = useQuery({
    queryKey: ['director-pendingApprovals', ws],
    queryFn: () => request<Page<Approval>>(`/api/v1/workspaces/${ws}/director/approvals`),
  })

  const needsProject = selectedAction?.needs_project !== false
  // Require a deliberate choice. Selecting a project resets the previous choice so an
  // action can never silently bind to another project's newest content.
  const visibleContentId =
    contentId && (contents.data?.items ?? []).some((content) => content.id === contentId) ? contentId : ''
  const canSubmit = Boolean(
    selectedAction &&
      objective.trim().length >= 3 &&
      (!needsProject || visibleProjectId) &&
      (!selectedAction.needs_content || visibleContentId),
  )

  const runtimeTask = useQuery({
    queryKey: ['ai-task', ws, runtimeTaskId],
    queryFn: () => request<AiTask>(`/api/v1/workspaces/${ws}/ai-tasks/${runtimeTaskId}`),
    enabled: Boolean(runtimeTaskId),
    refetchInterval: (query) =>
      query.state.data && ['queued', 'running'].includes(query.state.data.status) ? 1500 : false,
  })
  const startRuntimeCheck = useMutation({
    mutationFn: () =>
      request<AiTaskAccepted>(`/api/v1/workspaces/${ws}/ai-tasks`, {
        method: 'POST',
        body: { task_type: 'runtime_probe', input: { instruction: '自检当前工作区与部署模型连接' } },
      }),
    onSuccess: (task) => {
      setRuntimeTaskId(task.task_id)
      void qc.invalidateQueries({ queryKey: taskQueryKey(ws) })
    },
  })

  // The task list reads ``['tasks', ws, ...]``; invalidating a different key would
  // leave the new probe invisible until a manual refresh.
  const taskQueryKey = (workspaceId: string) => ['tasks', workspaceId]

  const interpret = useMutation({
    mutationFn: () =>
      request<WorkflowHPreview>(`/api/v1/workspaces/${ws}/director/workflow-h-previews`, {
        method: 'POST',
        body: workflowHPreviewBody(instruction, hProjectIdVisible, hContentIdVisible),
      }),
    onSuccess: (preview) => {
      setHPreview(preview)
      setIncludeResearch(true)
      void qc.invalidateQueries({ queryKey: taskQueryKey(ws) })
    },
  })
  const confirmH = useMutation({
    mutationFn: (preview: WorkflowHPreview) => {
      if (preview.kind === 'action') {
        const body = workflowHActionConfirmationBody(preview, instruction)
        return request<DirectorProposal>(`/api/v1/workspaces/${ws}/director/workflow-h-confirmations/actions`, {
          method: 'POST',
          body,
        })
      }
      if (preview.kind === 'dynamic') {
        const body = workflowHDynamicConfirmationBody(preview, instruction, includeResearch)
        return request<DynamicProposal>(`/api/v1/workspaces/${ws}/director/workflow-h-confirmations/dynamic`, {
          method: 'POST',
          body,
        })
      }
      throw new Error('该结果没有可确认的待批准计划')
    },
    onSuccess: () => {
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['director-plans', ws] })
      void qc.invalidateQueries({ queryKey: ['director-pendingApprovals', ws] })
    },
  })
  const create = useMutation({
    mutationFn: () =>
      request<DirectorProposal>(`/api/v1/workspaces/${ws}/director/proposals`, {
        method: 'POST',
        body: proposalBody(
          action,
          objective,
          visibleProjectId,
          selectedAction?.needs_content ? visibleContentId : undefined,
          autoRevise,
        ),
      }),
    onSuccess: () => {
      setOffset(0)
      void qc.invalidateQueries({ queryKey: ['director-plans', ws] })
      void qc.invalidateQueries({ queryKey: ['director-pendingApprovals', ws] })
    },
  })
  const approve = useMutation({
    mutationFn: (planId: string) =>
      request<unknown>(`/api/v1/workspaces/${ws}/plans/${planId}/approve`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['director-plans', ws] })
      void qc.invalidateQueries({ queryKey: ['director-pendingApprovals', ws] })
    },
  })
  const cancel = useMutation({
    mutationFn: (planId: string) =>
      request<unknown>(`/api/v1/workspaces/${ws}/plans/${planId}/cancel`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['director-plans', ws] })
      void qc.invalidateQueries({ queryKey: ['director-pendingApprovals', ws] })
    },
  })

  return (
    <div className="space-y-5">
      <Card className="border-gold-400/25 bg-gold-400/5 p-4 text-[12.5px] leading-relaxed text-mist-300">
        <span className="font-medium text-gold-400">受控计划提案，不是自主执行。</span>{' '}
        目标只会映射到服务端已登记的工作流；创建后等待人工批准，不调用模型、不写业务产物，也不会自动审批或发布。
      </Card>

      <EvidenceChainPanel ws={ws} />

      <Card className="border-ember-400/20 p-4">
        <h2 className="font-display text-[17px] text-mist-100">自然语言指令 · 仅解析预览</h2>
        <p className="mt-1 text-[12.5px] leading-relaxed text-mist-300">
          模型只把指令分类到已登记动作或服务端动态草案。解析不会创建计划或业务任务；内容必须由你明确选择，系统不会使用“最新内容”。
        </p>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <Field label="项目" hint={projects.isError ? '项目列表加载失败' : '动态草案必须选择项目'}>
            <select
              className={inputClass}
              value={hProjectIdVisible}
              onChange={(e) => {
                setHProjectId(e.target.value)
                setHContentId('')
                setHPreview(null)
              }}
            >
              <option value="">仅工作区级动作 / 请选择项目</option>
              {(projects.data?.items ?? []).filter((p) => p.status !== 'archived').map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </Field>
          <Field label="内容（可选）" hint={hProjectIdVisible ? '仅列出所选项目的内容' : '先选择项目'}>
            <select
              className={inputClass}
              value={hContentIdVisible}
              disabled={!hProjectIdVisible}
              onChange={(e) => {
                setHContentId(e.target.value)
                setHPreview(null)
              }}
            >
              <option value="">不指定内容</option>
              {(hContents.data?.items ?? []).map((content) => (
                <option key={content.id} value={content.id}>{content.title} · {content.status}</option>
              ))}
            </select>
          </Field>
          <div className="md:col-span-2">
            <Field label="用一句话描述目标">
              <textarea
                className={`${inputClass} min-h-20`}
                maxLength={2000}
                value={instruction}
                onChange={(e) => {
                  setInstruction(e.target.value)
                  setHPreview(null)
                }}
                placeholder="例如：为已选内容审核脚本，并给出可执行的修改建议"
              />
            </Field>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {canWrite ? (
            <Button
              size="sm"
              loading={interpret.isPending}
              disabled={instruction.trim().length < 3}
              onClick={() => interpret.mutate()}
            >
              解析指令（会调用模型）
            </Button>
          ) : <span className="text-[12px] text-fg-muted">解析指令需要 editor 及以上权限</span>}
          <span className="text-[11px] text-fg-muted">会消耗当前工作区模型预算并记录用量。</span>
        </div>
        {interpret.isError ? (
          <p className="mt-3 rounded-md border border-ember-500/30 bg-ember-500/5 px-3 py-2 text-[12.5px] text-ember-400">
            解析失败：{proposalError(interpret.error)}
          </p>
        ) : null}
        {hPreview ? (
          <div className="mt-4 rounded-lg border border-ink-700 bg-ink-900/40 p-3.5 text-[12.5px]">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill
                status={hPreview.kind === 'blocked' ? 'failed' : hPreview.kind === 'clarification' ? 'paused' : 'pending'}
                label={hPreview.kind === 'action' ? '动作预览' : hPreview.kind === 'dynamic' ? '动态草案预览' : hPreview.kind === 'clarification' ? '需要补充信息' : '已阻断'}
              />
              <span className="font-medium text-mist-100">
                {hPreview.action_label ?? hPreview.dynamic_mode ?? '未生成可执行计划'}
              </span>
            </div>
            <p className="mt-2 text-mist-300">理由：{hPreview.reason}</p>
            {hPreview.objective ? <p className="mt-1 text-mist-300">目标：{objectiveLabel(hPreview.objective)}</p> : null}
            {hPreview.kind === 'clarification' ? (
              <p className="mt-2 text-gold-400">
                请补充：{hPreview.missing_fields.map((f) => WORKFLOW_H_MISSING_LABELS[f] ?? f).join('、') || '更明确的指令'}
              </p>
            ) : null}
            {hPreview.steps.length ? (
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-mist-300">
                {hPreview.steps.map((step) => (
                  <li key={step.key}>
                    <span className="text-mist-100">{step.label}</span>：{step.purpose}
                    {step.depends_on.length ? <span className="text-fg-muted">（依赖 {step.depends_on.join('、')}）</span> : null}
                  </li>
                ))}
              </ol>
            ) : null}
            {hPreview.warnings.length ? (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-gold-400">
                {hPreview.warnings.map((warning) => <li key={warning}>{warning}</li>)}
              </ul>
            ) : null}
            <p className="mt-2 text-[11.5px] text-fg-muted">
              仅解析，未创建业务计划：{hPreview.creates_business_plan === false && hPreview.creates_business_tasks === false ? '是' : '状态未知'}。
              解析任务 {hPreview.preview_task.task_id.slice(0, 8)} · {hPreview.preview_task.provider ?? 'provider 未知'} / {hPreview.preview_task.model ?? 'model 未知'}
              {' '}· {hPreview.preview_task.prompt_tokens ?? 0} + {hPreview.preview_task.completion_tokens ?? 0} tokens
            </p>
            {hPreview.kind === 'dynamic' ? (
              <label className="mt-3 flex items-center gap-2 text-mist-300">
                <input type="checkbox" checked={includeResearch} onChange={(e) => setIncludeResearch(e.target.checked)} />
                包含研究步骤（仅移除无依赖的 research 时可不选）
              </label>
            ) : null}
            {canWrite && (hPreview.kind === 'action' || hPreview.kind === 'dynamic') ? (
              <Button
                className="mt-3"
                size="sm"
                loading={confirmH.isPending}
                onClick={() => confirmH.mutate(hPreview)}
              >
                确认创建待批准计划
              </Button>
            ) : null}
            {confirmH.isError ? <p className="mt-2 text-ember-400">确认失败：{proposalError(confirmH.error)}</p> : null}
            {confirmH.isSuccess ? (
              <p className="mt-2 text-moss-400">
                已创建 {PLAN_STATUS_LABELS[confirmH.data.status] ?? confirmH.data.status} 的计划；尚未执行，仍需人工批准。
                <Link to={confirmH.data.project_id ? `/projects/${confirmH.data.project_id}` : '/ai-team'} className="ml-2 underline underline-offset-2">查看计划</Link>
              </p>
            ) : null}
          </div>
        ) : null}
      </Card>

      <Card className="p-4">
        <h2 className="font-display text-[17px] text-mist-100">描述目标</h2>
        {actions.isLoading ? <Skeleton className="mt-3 h-36" /> : actions.isError ? (
          <ErrorState error={actions.error} onRetry={() => void actions.refetch()} />
        ) : (
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <Field label="动作">
              <select
                className={inputClass}
                value={action}
                onChange={(e) => {
                  setAction(e.target.value)
                  setContentId('')
                  setAutoRevise(false)
                }}
              >
                <option value="">请选择动作</option>
                {(actions.data?.items ?? []).map((a) => (
                  <option key={a.key} value={a.key}>{a.label}</option>
                ))}
              </select>
            </Field>
            {needsProject ? (
              <Field label="项目" hint={projects.isError ? '项目列表加载失败，无法创建提案' : undefined}>
                <select className={inputClass} value={visibleProjectId} onChange={(e) => {
                    setProjectId(e.target.value)
                    setContentId('')
                  }}>
                  {!visibleProjectId ? <option value="">暂无可选项目</option> : null}
                  {(projects.data?.items ?? []).filter((p) => p.status !== 'archived').map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </Field>
            ) : (
              <div className="rounded-lg border border-ink-700 bg-ink-900/40 p-3 text-[12px] text-mist-300">
                工作区级动作：不需要项目。它只生成下一步建议，不修改任何项目。
              </div>
            )}
            {selectedAction?.needs_content ? (
              <Field label="内容" hint={contents.isError ? '内容列表加载失败，无法创建提案' : contents.isLoading ? '加载中…' : '只列出当前项目下已有内容；不会自动选择最新内容'}>
                <select className={inputClass} value={visibleContentId} onChange={(e) => setContentId(e.target.value)}>
                  <option value="">请选择内容…</option>
                  {(contents.data?.items ?? []).map((content) => (
                    <option key={content.id} value={content.id}>{content.title} · {content.status}</option>
                  ))}
                </select>
              </Field>
            ) : null}
            {action === 'script_revision_loop' ? (
              <div className="md:col-span-2 rounded-lg border border-gold-400/25 bg-gold-400/5 p-3 text-[12px] leading-relaxed text-mist-300">
                <label className="flex items-start gap-2">
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    checked={autoRevise}
                    onChange={(e) => setAutoRevise(e.target.checked)}
                  />
                  <span>
                    <span className="font-medium text-gold-400">批准计划时预授权最多 2 轮自动返修</span>
                    <br />
                    仅在复查结论仍为「revise」时继续下一轮；通过、达到 2 轮上限或预算不足都会停在人工抽查点。不会自动批准或发布内容。
                  </span>
                </label>
              </div>
            ) : null}
            <div className="md:col-span-2">
              <Field label="目标描述" hint="描述你希望达成的结果；系统不会根据文本猜测未登记的工作流。">
                <textarea
                  className={`${inputClass} min-h-24`}
                  value={objective}
                  maxLength={2000}
                  onChange={(e) => setObjective(e.target.value)}
                  placeholder="例如：为下月通勤裤系列生成一组能引发到店咨询的脚本"
                />
              </Field>
            </div>
            <div className="flex items-center gap-3 md:col-span-2">
              {canWrite ? (
                <Button loading={create.isPending} disabled={!canSubmit} onClick={() => create.mutate()}>
                  生成计划提案
                </Button>
              ) : (
                <span className="text-[12px] text-fg-muted">只读：创建提案需要 editor 及以上权限</span>
              )}
              {selectedAction ? <span className="text-[12px] text-fg-muted">映射到 {selectedAction.workflow_key}</span> : null}
            </div>
          </div>
        )}
        {create.isError ? (
          <p className="mt-3 rounded-md border border-ember-500/30 bg-ember-500/5 px-3 py-2 text-[12.5px] text-ember-400">
            提案未创建：{proposalError(create.error)}
          </p>
        ) : null}
        {create.isSuccess ? (
          <div className="mt-3 rounded-md border border-moss-400/30 bg-moss-400/5 px-3 py-2 text-[12.5px] text-moss-400">
            已创建 {PLAN_STATUS_LABELS[create.data.status] ?? create.data.status} 的计划
            <Link to={create.data.project_id ? `/projects/${create.data.project_id}` : '/ai-team'} className="ml-2 underline underline-offset-2">查看与批准</Link>
            <span className="ml-2 font-mono text-[11px]">模板 SHA {create.data.workflow_template_sha256.slice(0, 12)}</span>
          </div>
        ) : null}
      </Card>

      <div className="grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <section className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-[17px] text-mist-100">近期计划</h2>
            <span className="text-[12px] text-fg-muted">共 {plans.data?.total ?? 0} 个</span>
          </div>
          {plans.isLoading ? <Skeleton className="h-48" /> : plans.isError ? (
            <ErrorState error={plans.error} onRetry={() => void plans.refetch()} />
          ) : (plans.data?.items.length ?? 0) === 0 ? (
            <EmptyState title="还没有计划" body="从上方选择一个动作并描述目标，生成第一个待批准计划。" />
          ) : (
            <div className="space-y-2">
              {plans.data?.items.map((plan) => (
                <Card key={plan.id} className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-[13.5px] text-mist-100">{plan.title}</p>
                      <p className="mt-1 font-mono text-[11px] text-fg-muted">{plan.workflow_key}</p>
                    </div>
                    <StatusPill status={plan.status} label={PLAN_STATUS_LABELS[plan.status] ?? plan.status} />
                  </div>
                  <p className="mt-2 line-clamp-2 text-[12.5px] text-mist-300">{plan.objective}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-[11.5px] text-fg-muted">
                    <span>{formatTime(plan.created_at)}</span>
                    {plan.workflow_template_sha256 ? <span className="font-mono">模板 SHA {plan.workflow_template_sha256.slice(0, 10)}</span> : null}
                    {plan.project_id ? <Link to={`/projects/${plan.project_id}`} className="text-ember-400 hover:underline">打开项目</Link> : null}
                  </div>
                  {canWrite && plan.status === 'awaiting_approval' && plan.project_id ? (
                    <div className="mt-3 flex items-center gap-2">
                      <Button size="sm" loading={approve.isPending} onClick={() => approve.mutate(plan.id)}>批准并执行</Button>
                      <Button size="sm" variant="outline" loading={cancel.isPending} onClick={() => cancel.mutate(plan.id)}>取消计划</Button>
                    </div>
                  ) : null}
                </Card>
              ))}
              <Pager total={plans.data?.total ?? 0} offset={offset} limit={PAGE} onChange={setOffset} />
            </div>
          )}
          {approve.isError ? <p className="text-[12px] text-ember-400">批准失败：{proposalError(approve.error)}</p> : null}
          {cancel.isError ? <p className="text-[12px] text-ember-400">取消失败：{proposalError(cancel.error)}</p> : null}
        </section>

        <section className="space-y-2">
          <h2 className="font-display text-[17px] text-mist-100">运行态自检</h2>
          <Card className="p-3.5 text-[12.5px]">
            {runtimeChecks.isLoading ? <Skeleton className="h-12" /> : runtimeChecks.isError ? (
              <p className="text-ember-400">无法读取运行态自检，模型接入状态未知。</p>
            ) : (runtimeChecks.data?.items.length ?? 0) === 0 ? (
              <p className="text-mist-300">尚无成功的运行态自检记录；这不等于模型在线，也不等于内容质量合格。</p>
            ) : (
              runtimeChecks.data?.items.map((task) => (
                <div key={task.id} className="border-b border-ink-800 py-2 last:border-0 last:pb-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-mist-100">{task.model_provider ?? 'provider 未知'} · {task.model_name ?? 'model 未知'}</span>
                    <StatusPill status="succeeded" label="最近一次成功" />
                  </div>
                  <p className="mt-1 text-[11.5px] text-fg-muted">{formatTime(task.finished_at ?? task.created_at)} · 已走通 provider、Schema 与任务追踪</p>
                </div>
              ))
            )}
            {runtimeTask.data ? (
              <p className={`mt-2 ${runtimeTask.data.status === 'failed' ? 'text-ember-400' : 'text-mist-300'}`}>
                本次自检：{runtimeTask.data.status === 'succeeded' ? '成功' : runtimeTask.data.status === 'failed' ? `失败 · ${runtimeTask.data.error_message ?? runtimeTask.data.error_code ?? '未知原因'}` : '执行中…'}
              </p>
            ) : null}
            {startRuntimeCheck.isError ? <p className="mt-2 text-ember-400">无法发起自检：{proposalError(startRuntimeCheck.error)}</p> : null}
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {canWrite ? (
                <Button size="sm" variant="outline" loading={startRuntimeCheck.isPending} onClick={() => startRuntimeCheck.mutate()}>
                  发起真实模型自检
                </Button>
              ) : <span className="text-fg-muted">发起自检需要 editor 及以上权限</span>}
              <span className="text-[11px] text-fg-muted">会真实调用当前部署的模型一次，并记录用量。</span>
            </div>
            <p className="mt-2 text-[11px] text-fg-muted">这是部署级自检，不代表单次内容质量；失败时请到任务中心查看原因。</p>
          </Card>

          <h2 className="font-display text-[17px] text-mist-100">待处理审批</h2>
          {pendingApprovals.isLoading ? <Skeleton className="h-36" /> : pendingApprovals.isError ? (
            <ErrorState error={pendingApprovals.error} onRetry={() => void pendingApprovals.refetch()} />
          ) : (pendingApprovals.data?.items.length ?? 0) === 0 ? (
            <Card className="p-5 text-[13px] text-mist-300">当前没有待批准的计划。</Card>
          ) : (
            pendingApprovals.data?.items.map((a) => (
              <Card key={a.id} className="p-3.5 text-[12.5px]">
                <p className="text-mist-100">{a.title}</p>
                <p className="mt-1 text-fg-muted">{formatTime(a.created_at)}</p>
              </Card>
            ))
          )}
        </section>
      </div>
    </div>
  )
}
