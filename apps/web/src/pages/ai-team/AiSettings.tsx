import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Button, Card, ErrorState, Field, Skeleton, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { routingBody, routingForm, routingSummary, type AiRouting } from '../../lib/ai-routing'
import { useAuth } from '../../lib/auth'

export function AiSettings({ ws }: { ws: string }) {
  const qc = useQueryClient()
  const { workspace } = useAuth()
  const canEdit = workspace?.role === 'owner' || workspace?.role === 'admin'
  const routing = useQuery({
    queryKey: ['ai-routing', ws],
    queryFn: () => request<AiRouting>(`/api/v1/workspaces/${ws}/ai-settings/routing`),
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
  const { models, maxTokens, timeoutSeconds, providerMode } = draft

  const save = useMutation({
    mutationFn: () =>
      request<AiRouting>(`/api/v1/workspaces/${ws}/ai-settings/routing`, {
        method: 'PUT',
        body: routingBody(models, maxTokens, timeoutSeconds, providerMode),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ai-routing', ws] })
    },
  })

  if (routing.isLoading) return <Skeleton className="h-40" />
  if (routing.isError) return <ErrorState error={routing.error} onRetry={() => void routing.refetch()} />
  if (!routing.data) return null
  const data = routing.data

  return (
    <div className="space-y-4">
      <Card className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="font-display text-lg text-mist-100">工作区模型路由</h2>
            <p className="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              只选择模型与执行上限；API 地址和密钥由部署环境管理，工作区无法读取或覆盖。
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
